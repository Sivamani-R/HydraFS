import threading
import time
import socket
import uuid
import json
import os
from network import send_message, receive_message, request

class NameNodeSingleton:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(NameNodeSingleton, cls).__new__(cls)
                cls._instance._init()
            return cls._instance

    def _init(self):
        self.datanodes = {}  # datanode_name -> {"host": host, "port": port, "last_heartbeat": time, "pending_deletes": []}
        self.files = {}      # file_id -> {"filename": filename, "chunks": [chunk_id_1, ...]}
        self.chunks = {}     # chunk_id -> [datanode_name_1, datanode_name_2]
        self.transactions = {} # tid -> {"filename": filename, "chunks": list, "timestamp": time, "chunk_map": {}}
        self.config = {
            "chunk_size": 256 * 1024,
            "replication_factor": 2
        }
        self.fs_lock = threading.Lock()
        self.running = True
        
        # Log for crash recovery / state persistence
        self.log_file = "namenode_metadata.json"
        self._load_metadata()

        # Background thread for heartbeats and dirty transaction cleanup
        self.monitor_thread = threading.Thread(target=self._monitor_cluster, daemon=True)
        self.monitor_thread.start()

    def _save_metadata(self):
        # A simple approach to avoid data loss: save metadata to file.
        data = {
            "files": self.files,
            "chunks": self.chunks,
            "config": self.config
        }
        with open(self.log_file, "w") as f:
            json.dump(data, f)

    def _load_metadata(self):
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, "r") as f:
                    data = json.load(f)
                    
                    loaded_files = data.get("files", {})
                    migrated_files = {}
                    for key, val in loaded_files.items():
                        if "filename" not in val:
                            # Old schema: key is filename, val has unique 'id'
                            actual_id = val.get("id", key)
                            if actual_id == key: 
                                import uuid
                                actual_id = uuid.uuid4().hex[:12]
                            migrated_files[actual_id] = {"filename": key, "chunks": val.get("chunks", [])}
                        else:
                            migrated_files[key] = val
                    self.files = migrated_files
                    
                    self.chunks = data.get("chunks", {})
                    if "config" in data:
                        self.config = data["config"]
            except Exception:
                pass

    def _monitor_cluster(self):
        while self.running:
            time.sleep(10)
            now = time.time()
            with self.fs_lock:
                # 1. Check heartbeats
                dead_nodes = []
                for dn, info in self.datanodes.items():
                    if now - info["last_heartbeat"] > 30: # 30s timeout
                        dead_nodes.append(dn)
                for dn in dead_nodes:
                    print(f"[NameNode] DataNode {dn} is DEAD.")
                    del self.datanodes[dn]

                # 2. Check stale transactions for ACID (rollback)
                stale_tids = []
                for tid, tinfo in self.transactions.items():
                    if now - tinfo["timestamp"] > 60: # 60s transaction timeout
                        stale_tids.append(tid)
                for tid in stale_tids:
                    print(f"[NameNode] Transaction {tid} timed out. Aborting.")
                    self._abort_transaction_locked(tid)

    def _abort_transaction_locked(self, tid):
        tinfo = self.transactions.pop(tid, None)
        if not tinfo: return
        # Tell allocated datanodes to delete these chunks
        for chunk_id, dns in tinfo["chunk_map"].items():
            for dn in dns:
                if dn in self.datanodes:
                    self.datanodes[dn].setdefault("pending_deletes", []).append(chunk_id)

    def handle_heartbeat(self, data):
        dn_name = data.get("name")
        host = data.get("host")
        port = data.get("port")
        with self.fs_lock:
            if dn_name not in self.datanodes:
                print(f"[NameNode] DataNode {dn_name} joined/reconnected.")
            
            # Send pending deletes back if any
            pending = self.datanodes.get(dn_name, {}).get("pending_deletes", [])
            self.datanodes[dn_name] = {
                "host": host,
                "port": port,
                "last_heartbeat": time.time(),
                "pending_deletes": []
            }
            return {"status": "ok", "pending_deletes": pending}

    def begin_upload(self, data):
        filename = data.get("filename")
        filesize = data.get("filesize", 1)  # passed from client
        
        with self.fs_lock:
            active_dns = list(self.datanodes.keys())
            if not active_dns:
                return {"status": "error", "message": "No active DataNodes available."}
            
            chunk_size = int(self.config.get("chunk_size", 256 * 1024))
            replication_factor = min(int(self.config.get("replication_factor", 2)), len(active_dns))
            
            import math
            num_chunks = math.ceil(filesize / chunk_size) if filesize > 0 else 1
            
            tid = str(uuid.uuid4())
            file_id = uuid.uuid4().hex[:12] # Generate unique id for file
            chunk_map = {}
            chunks_list = []
            
            # Simple round robin for chunk placement
            for i in range(num_chunks):
                chunk_id = f"{file_id}_chunk_{i}_{uuid.uuid4().hex[:8]}"
                chunks_list.append(chunk_id)
                
                # Pick datanodes
                selected_dns = []
                for j in range(replication_factor):
                    dn = active_dns[(i + j) % len(active_dns)]
                    selected_dns.append(dn)
                chunk_map[chunk_id] = selected_dns

            self.transactions[tid] = {
                "file_id": file_id,
                "filename": filename,
                "chunks": chunks_list,
                "chunk_map": chunk_map,
                "timestamp": time.time()
            }
            
            dn_info = {dn: {"host": self.datanodes[dn]["host"], "port": self.datanodes[dn]["port"]} 
                       for dn in active_dns}
            
            return {
                "status": "ok", 
                "transaction_id": tid,
                "file_id": file_id,
                "chunk_size": chunk_size,
                "chunk_map": chunk_map,
                "datanodes": dn_info
            }

    def commit_upload(self, data):
        tid = data.get("transaction_id")
        with self.fs_lock:
            if tid not in self.transactions:
                return {"status": "error", "message": "Invalid or expired transaction."}
            
            tinfo = self.transactions.pop(tid)
            file_id = tinfo["file_id"]
            self.files[file_id] = {
                "filename": tinfo["filename"],
                "chunks": tinfo["chunks"]
            }
            for chunk_id, dns in tinfo["chunk_map"].items():
                self.chunks[chunk_id] = dns
            
            self._save_metadata()
            return {"status": "ok"}
            
    def abort_upload(self, data):
        tid = data.get("transaction_id")
        with self.fs_lock:
            self._abort_transaction_locked(tid)
            return {"status": "ok"}

    def get_file_info(self, data):
        file_id = data.get("file_id")
        with self.fs_lock:
            if file_id not in self.files:
                return {"status": "error", "message": "File ID not found."}
            
            finfo = self.files[file_id]
            file_chunks = finfo["chunks"]
            chunk_locations = {}
            for cid in file_chunks:
                chunk_locations[cid] = self.chunks.get(cid, [])
                
            dn_info = {dn: {"host": self.datanodes[dn]["host"], "port": self.datanodes[dn]["port"]} 
                       for dn in self.datanodes}
                       
            return {
                "status": "ok",
                "filename": finfo["filename"],
                "chunks": file_chunks,
                "chunk_locations": chunk_locations,
                "datanodes": dn_info
            }

    def list_files(self, data):
        with self.fs_lock:
            files_list = [{"id": finfo.get("id", fid), "name": finfo.get("filename", fid)} for fid, finfo in self.files.items()]
            return {"status": "ok", "files": files_list}

    def delete_file(self, data):
        file_id = data.get("file_id")
        with self.fs_lock:
            if file_id not in self.files:
                return {"status": "error", "message": "File ID not found."}
            
            finfo = self.files.pop(file_id)
            for cid in finfo["chunks"]:
                dns = self.chunks.pop(cid, [])
                for dn in dns:
                    if dn in self.datanodes:
                        self.datanodes[dn].setdefault("pending_deletes", []).append(cid)
            
            self._save_metadata()
            return {"status": "ok"}

    def rename_file(self, data):
        file_id = data.get("file_id")
        new_name = data.get("new_name")
        with self.fs_lock:
            if file_id not in self.files:
                return {"status": "error", "message": "File ID not found."}
                
            self.files[file_id]["filename"] = new_name
            self._save_metadata()
            return {"status": "ok"}
            
    def set_config(self, data):
        key = data.get("key")
        value = data.get("value")
        with self.fs_lock:
            if key in ["chunk_size", "replication_factor"]:
                try:
                    self.config[key] = int(value)
                    self._save_metadata()
                    return {"status": "ok", "message": f"Config {key} updated to {value}"}
                except ValueError:
                    return {"status": "error", "message": "Value must be an integer."}
            self._save_metadata()
            return {"status": "error", "message": "Invalid config key."}


def handle_client(conn, addr, master):
    try:
        data = receive_message(conn)
        if not data: return
        
        cmd = data.get("command")
        resp = {"status": "error", "message": "Unknown command"}
        
        if cmd == "heartbeat":
            resp = master.handle_heartbeat(data)
        elif cmd == "begin_upload":
            resp = master.begin_upload(data)
        elif cmd == "commit_upload":
            resp = master.commit_upload(data)
        elif cmd == "abort_upload":
            resp = master.abort_upload(data)
        elif cmd == "get_file_info":
            resp = master.get_file_info(data)
        elif cmd == "list_files":
            resp = master.list_files(data)
        elif cmd == "delete_file":
            resp = master.delete_file(data)
        elif cmd == "rename_file":
            resp = master.rename_file(data)
        elif cmd == "set_config":
            resp = master.set_config(data)
            
        send_message(conn, resp)
    finally:
        conn.close()

def start_namenode(port=5000):
    master = NameNodeSingleton()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("0.0.0.0", port))
    server.listen(10)
    print(f"[NameNode] Started on port {port}. Waiting for connections...")
    
    try:
        while True:
            conn, addr = server.accept()
            threading.Thread(target=handle_client, args=(conn, addr, master), daemon=True).start()
    except KeyboardInterrupt:
        print("\n[NameNode] Shutting down.")
        master.running = False
