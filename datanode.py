import os
import time
import base64
import socket
import threading
from network import send_message, receive_message, request

class DataNode:
    def __init__(self, name, host, port, namenode_host, namenode_port):
        self.name = name
        self.host = host
        self.port = port
        self.namenode_host = namenode_host
        self.namenode_port = namenode_port
        self.storage_dir = f"datanode_{self.name}_storage"
        self.running = True
        
        if not os.path.exists(self.storage_dir):
            os.makedirs(self.storage_dir)
            
        # Start heartbeat
        self.hb_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self.hb_thread.start()
        
    def _heartbeat_loop(self):
        while self.running:
            msg = {
                "command": "heartbeat",
                "name": self.name,
                "host": self.host,
                "port": self.port
            }
            resp = request(self.namenode_host, self.namenode_port, msg)
            if resp and resp.get("status") == "ok":
                # Handle any pending deletes for ACID rollback or user delete
                deletes = resp.get("pending_deletes", [])
                for cid in deletes:
                    self._delete_chunk(cid)
            else:
                print(f"[{self.name}] Could not reach NameNode.")
                
            time.sleep(10) # 10s heartbeat
            
    def _delete_chunk(self, chunk_id):
        path = os.path.join(self.storage_dir, chunk_id)
        if os.path.exists(path):
            try:
                os.remove(path)
                print(f"[{self.name}] Deleted chunk {chunk_id}")
            except OSError:
                pass

    def handle_client(self, conn, addr):
        try:
            data = receive_message(conn)
            if not data: return
            
            cmd = data.get("command")
            resp = {"status": "error", "message": "Unknown DataNode command"}
            
            if cmd == "upload_chunk":
                chunk_id = data.get("chunk_id")
                b64_data = data.get("data")
                chunk_data = base64.b64decode(b64_data)
                
                path = os.path.join(self.storage_dir, chunk_id)
                with open(path, "wb") as f:
                    f.write(chunk_data)
                print(f"[{self.name}] Stored chunk {chunk_id} ({len(chunk_data)} bytes)")
                resp = {"status": "ok"}
                
            elif cmd == "download_chunk":
                chunk_id = data.get("chunk_id")
                path = os.path.join(self.storage_dir, chunk_id)
                if os.path.exists(path):
                    with open(path, "rb") as f:
                        chunk_data = f.read()
                    b64_data = base64.b64encode(chunk_data).decode('utf-8')
                    resp = {"status": "ok", "data": b64_data}
                else:
                    resp = {"status": "error", "message": "Chunk not found on this node."}
                    
            send_message(conn, resp)
        except Exception as e:
            print(f"[{self.name}] Error handling client: {e}")
        finally:
            conn.close()

    def start(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("0.0.0.0", self.port))
        server.listen(10)
        print(f"[{self.name}] DataNode started on port {self.port}. Storage: {self.storage_dir}")
        
        try:
            while True:
                conn, addr = server.accept()
                threading.Thread(target=self.handle_client, args=(conn, addr), daemon=True).start()
        except KeyboardInterrupt:
            print(f"\n[{self.name}] Shutting down.")
            self.running = False

def start_datanode():
    print("--- DataNode Configuration ---")
    name = input("Enter DataNode Name (e.g., DN1): ").strip()
    port = int(input("Enter DataNode Port (e.g., 5001): ").strip())
    nn_host = input("Enter NameNode IP [127.0.0.1]: ").strip() or "127.0.0.1"
    nn_port = input("Enter NameNode Port [5000]: ").strip()
    nn_port = int(nn_port) if nn_port else 5000
    
    dn = DataNode(name, "127.0.0.1", port, nn_host, nn_port)
    dn.start()