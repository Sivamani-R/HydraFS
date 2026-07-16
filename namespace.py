
"""
Namespace Server (NameNode) - The Master Coordinator
Responsibilities:
- Maintains registry of active DataNodes in an SQLite database
- Tracks file and chunk metadata in an SQLite database
- Provides distribution plans for file uploads
- Routes read requests to appropriate DataNodes
- Handles upload failures and data cleanup
"""

import socket
import threading
import json
from datetime import datetime
import database

class NamespaceServer:
    def __init__(self, host='localhost', port=9000):
        self.host = host
        self.port = port
        database.create_schema()

    @staticmethod
    def _recv_exact(conn, num_bytes):
        """Helper function to receive exactly num_bytes from socket."""
        data = b''
        while len(data) < num_bytes:
            chunk = conn.recv(num_bytes - len(data))
            if not chunk:
                raise ConnectionAbortedError(f"Connection closed while receiving. Expected {num_bytes} bytes, got {len(data)}")
            data += chunk
        return data

    def _get_datanodes(self):
        """Fetch all datanodes from the database"""
        conn = database.get_db_connection()
        datanodes = conn.execute('SELECT * FROM datanodes').fetchall()
        conn.close()
        return [dict(row) for row in datanodes]

    def _create_distribution_plan(self, filename, filesize):
        """
        Create a plan for distributing file chunks across DataNodes.
        Returns: List of {chunk_id, datanode_id, ip, port, start_byte, end_byte}
        """
        datanodes = self._get_datanodes()
        if not datanodes:
            return {"status": "error", "message": "No DataNodes available"}

        # Sort DataNodes by available space (largest first)
        available_nodes = sorted(
            datanodes,
            key=lambda x: x['available_space'],
            reverse=True
        )

        distribution_plan = []
        bytes_allocated = 0
        chunk_id_counter = 0

        for node in available_nodes:
            if bytes_allocated >= filesize:
                break

            chunk_size = min(
                filesize - bytes_allocated,
                node['available_space']
            )

            if chunk_size <= 0:
                continue

            chunk_id = f"{filename}_chunk_{chunk_id_counter}"
            chunk_info = {
                'chunk_id': chunk_id,
                'datanode_id': node['id'],
                'ip': node['ip'],
                'port': node['port'],
                'start_byte': bytes_allocated,
                'end_byte': bytes_allocated + chunk_size,
                'size': chunk_size,
                'sequence_order': chunk_id_counter
            }

            distribution_plan.append(chunk_info)
            bytes_allocated += chunk_size
            chunk_id_counter += 1

        if bytes_allocated < filesize:
            return {
                "status": "error",
                "message": f"Insufficient storage. Need {filesize}, have {bytes_allocated}"
            }

        return {"status": "success", "plan": distribution_plan}

    def _cleanup_file_by_id(self, file_id, conn):
        """
        Utility to clean up a file and its chunks given a file_id and a db connection.
        This restores datanode space and deletes the file and chunk records.
        """
        print(f"[NAMESPACE] Cleaning up metadata for file ID: {file_id}")
        # Find chunks associated with the file to restore datanode space
        chunks_to_delete = conn.execute("SELECT * FROM chunks WHERE file_id = ?", (file_id,)).fetchall()

        for chunk in chunks_to_delete:
            # Only restore space if the chunk was considered 'pending' or 'completed'
            # (i.e., space was actually reserved)
            conn.execute(
                "UPDATE datanodes SET available_space = available_space + ? WHERE id = ?",
                (chunk['size'], chunk['datanode_id'])
            )

        # Delete the records
        conn.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))
        conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
        # The calling function is responsible for committing the transaction

    def _handle_upload_request(self, data):
        """
        Handle UPLOAD request from client.
        Checks for existing files, cleans up failed uploads, and returns a distribution plan.
        """
        filename = data['filename']
        filesize = data['filesize']
        print(f"[NAMESPACE] Upload request for {filename} ({filesize} bytes)")

        conn = database.get_db_connection()
        try:
            # Check if a file with this name already exists
            existing_file = conn.execute("SELECT id, status FROM files WHERE filename = ?", (filename,)).fetchone()
            if existing_file:
                if existing_file['status'] == 'completed':
                    conn.close()
                    return {"status": "error", "message": f"File '{filename}' already exists and is complete. Overwrite not supported."}
                else:
                    # If file is 'pending' or 'failed', clean it up before new upload
                    print(f"[NAMESPACE] Found existing file '{filename}' with status '{existing_file['status']}'. Replacing it.")
                    self._cleanup_file_by_id(existing_file['id'], conn)
                    # continue to create a new plan

            # Create a distribution plan
            result = self._create_distribution_plan(filename, filesize)

            if result['status'] == 'success':
                # Create a new file record with 'pending' status
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO files (filename, filesize, upload_time, status) VALUES (?, ?, ?, ?)",
                    (filename, filesize, datetime.now().isoformat(), 'pending')
                )
                file_id = cursor.lastrowid
                result['file_id'] = file_id  # Add file_id to the response plan

                # Store chunk metadata in the database
                for chunk in result['plan']:
                    cursor.execute(
                        """
                        INSERT INTO chunks (chunk_id, file_id, datanode_id, sequence_order, size, status)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (chunk['chunk_id'], file_id, chunk['datanode_id'], chunk['sequence_order'], chunk['size'], 'pending')
                    )
                    # Decrement datanode space for the new chunks
                    cursor.execute(
                        "UPDATE datanodes SET available_space = available_space - ? WHERE id = ?",
                        (chunk['size'], chunk['datanode_id'])
                    )
                conn.commit()
            
            return result

        except Exception as e:
            conn.rollback()
            print(f"[NAMESPACE] Error during upload request: {e}")
            return {"status": "error", "message": f"Database error during upload planning: {e}"}
        finally:
            conn.close()

    def _handle_chunk_uploaded(self, data):
        """
        Handle CHUNK_UPLOADED notification from the client.
        Updates the status of a chunk to 'completed'.
        """
        chunk_id = data['chunk_id']
        file_id = data['file_id']

        conn = database.get_db_connection()
        try:
            conn.execute("UPDATE chunks SET status = 'completed' WHERE chunk_id = ?", (chunk_id,))
            conn.commit()

            # Check if all chunks for the file are completed
            chunks = conn.execute("SELECT status FROM chunks WHERE file_id = ?", (file_id,)).fetchall()
            if all(c['status'] == 'completed' for c in chunks):
                conn.execute("UPDATE files SET status = 'completed' WHERE id = ?", (file_id,))
                conn.commit()
                print(f"[NAMESPACE] File with ID {file_id} fully uploaded.")

        except Exception as e:
            print(f"[NAMESPACE] Error updating chunk status: {e}")
            return {"status": "error", "message": "Database error"}
        finally:
            conn.close()

        return {"status": "success", "message": "Chunk status updated."}

    def _handle_upload_failed(self, data):
        """
        Handle UPLOAD_FAILED notification from the client.
        Uses the cleanup utility to remove all traces of the failed upload.
        """
        file_id = data['file_id']
        print(f"[NAMESPACE] Received upload failure notification for file ID: {file_id}")

        conn = database.get_db_connection()
        try:
            self._cleanup_file_by_id(file_id, conn)
            conn.commit()
            # In a real-world scenario, you would also loop through the chunks
            # and send 'DELETE_CHUNK' commands to the respective datanodes.
        except Exception as e:
            conn.rollback()
            print(f"[NAMESPACE] Error handling upload failure: {e}")
            return {"status": "error", "message": "Database error during cleanup"}
        finally:
            conn.close()

        return {"status": "success", "message": "Upload failure handled and metadata cleaned up."}

    def _send_delete_chunk_to_datanode(self, ip, port, chunk_id):
        """Send DELETE_CHUNK command to a DataNode"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)  # 5 second timeout
            sock.connect((ip, port))
            
            request = {'command': 'DELETE_CHUNK', 'chunk_id': chunk_id}
            request_data = json.dumps(request).encode()
            request_header = len(request_data).to_bytes(4, 'big')
            sock.sendall(request_header + request_data)
            
            resp_header = self._recv_exact(sock, 4)
            resp_length = int.from_bytes(resp_header, 'big')
            response = self._recv_exact(sock, resp_length)
            result = json.loads(response.decode())
            
            sock.close()
            return result
        except Exception as e:
            return {"status": "error", "message": f"Failed to delete chunk from {ip}:{port}: {e}"}

    def _handle_delete_file(self, data):
        """
        Handle DELETE_FILE request from client.
        Deletes chunks from DataNodes and then cleans up metadata.
        """
        filename = data['filename']
        print(f"[NAMESPACE] Delete file request for {filename}")

        conn = database.get_db_connection()
        try:
            file_rec = conn.execute("SELECT * FROM files WHERE filename = ? AND status = 'completed'", (filename,)).fetchone()

            if not file_rec:
                conn.close()
                return {"status": "error", "message": "File not found or upload is incomplete."}

            file_id = file_rec['id']
            # Get all chunks with their DataNode locations
            chunks_rec = conn.execute(
                """
                SELECT c.chunk_id, c.sequence_order, c.size, d.ip, d.port
                FROM chunks c
                JOIN datanodes d ON c.datanode_id = d.id
                WHERE c.file_id = ?
                ORDER BY c.sequence_order
                """,
                (file_id,)
            ).fetchall()
            
            chunks_info = [dict(row) for row in chunks_rec]
            print(f"[NAMESPACE] Deleting {len(chunks_info)} chunks for file '{filename}'")
            
            # Delete chunks from DataNodes
            failed_deletions = []
            for chunk in chunks_info:
                result = self._send_delete_chunk_to_datanode(
                    chunk['ip'], chunk['port'], chunk['chunk_id']
                )
                if result.get('status') != 'success':
                    print(f"[NAMESPACE] Warning: Failed to delete chunk {chunk['chunk_id']} from {chunk['ip']}:{chunk['port']}")
                    failed_deletions.append(chunk['chunk_id'])
            
            if failed_deletions and len(failed_deletions) == len(chunks_info):
                # All deletions failed, don't clean up metadata
                conn.close()
                return {"status": "error", "message": f"Failed to delete chunks from DataNodes. File still exists."}
            
            # Clean up metadata even if some deletions failed (chunks will be orphaned but metadata will be clean)
            if failed_deletions:
                print(f"[NAMESPACE] Warning: {len(failed_deletions)} chunks failed to delete but cleaning up metadata anyway")
            
            self._cleanup_file_by_id(file_id, conn)
            conn.commit()
            conn.close()
            
            print(f"[NAMESPACE] File '{filename}' deleted successfully")
            return {"status": "success", "message": f"File '{filename}' deleted successfully"}
            
        except Exception as e:
            conn.rollback()
            conn.close()
            print(f"[NAMESPACE] Error deleting file: {e}")
            return {"status": "error", "message": f"Database error during file deletion: {e}"}

    def _handle_get_file(self, data):
        """
        Handle GET_FILE request from client.
        Returns metadata about where chunks are located.
        """
        filename = data['filename']
        print(f"[NAMESPACE] Get file request for {filename}")

        conn = database.get_db_connection()
        file_rec = conn.execute("SELECT * FROM files WHERE filename = ? AND status = 'completed'", (filename,)).fetchone()

        if not file_rec:
            conn.close()
            return {"status": "error", "message": "File not found or upload is incomplete."}

        file_id = file_rec['id']
        chunks_rec = conn.execute(
            """
            SELECT c.chunk_id, c.sequence_order, c.size, d.ip, d.port
            FROM chunks c
            JOIN datanodes d ON c.datanode_id = d.id
            WHERE c.file_id = ?
            ORDER BY c.sequence_order
            """,
            (file_id,)
        ).fetchall()
        conn.close()

        chunks_info = [dict(row) for row in chunks_rec]
        return {
            "status": "success",
            "metadata": {
                'filename': file_rec['filename'],
                'filesize': file_rec['filesize'],
                'chunks': chunks_info
            }
        }

    def _handle_register_datanode(self, data):
        """Handle DataNode registration."""
        node_id = data['node_id']
        print(f"[NAMESPACE] DataNode registration request from {node_id}")

        conn = database.get_db_connection()
        try:
            conn.execute(
                """
                INSERT INTO datanodes (id, ip, port, available_space, registered_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    ip=excluded.ip,
                    port=excluded.port,
                    available_space=excluded.available_space,
                    registered_at=excluded.registered_at
                """,
                (node_id, data['ip'], data['port'], data['available_space'], datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            print(f"[NAMESPACE] Error registering datanode: {e}")
            return {"status": "error", "message": "Database error"}
        finally:
            conn.close()

        print(f"[NAMESPACE] DataNode registered: {node_id} at {data['ip']}:{data['port']}")
        return {"status": "success", "message": "DataNode registered"}

    def _handle_list_files(self):
        """List all completed files in the system."""
        print("[NAMESPACE] List files request")
        conn = database.get_db_connection()
        files_rec = conn.execute("SELECT filename, filesize, upload_time FROM files WHERE status = 'completed'").fetchall()
        
        files_info = []
        for row in files_rec:
            file_info = dict(row)
            # Get chunk count for each file
            count_rec = conn.execute(
                "SELECT COUNT(id) as count FROM chunks WHERE file_id = (SELECT id FROM files WHERE filename = ?)",
                (file_info['filename'],)
            ).fetchone()
            file_info['chunks'] = count_rec['count'] if count_rec else 0
            files_info.append(file_info)

        conn.close()
        return {"status": "success", "files": files_info}

    def handle_client(self, conn, addr):
        """Handle incoming client connections"""
        print(f"[NAMESPACE] Connection from {addr}")
        try:
            # Read exactly 4 bytes for header
            header = self._recv_exact(conn, 4)
            msg_length = int.from_bytes(header, 'big')
            # Read exactly msg_length bytes for request
            data = self._recv_exact(conn, msg_length)

            request = json.loads(data.decode())
            command = request.get('command')

            if command == 'UPLOAD':
                response = self._handle_upload_request(request)
            elif command == 'GET_FILE':
                response = self._handle_get_file(request)
            elif command == 'DELETE_FILE':
                response = self._handle_delete_file(request)
            elif command == 'REGISTER':
                response = self._handle_register_datanode(request)
            elif command == 'LIST_FILES':
                response = self._handle_list_files()
            elif command == 'CHUNK_UPLOADED':
                response = self._handle_chunk_uploaded(request)
            elif command == 'UPLOAD_FAILED':
                response = self._handle_upload_failed(request)
            else:
                response = {"status": "error", "message": "Unknown command"}

            response_data = json.dumps(response).encode()
            response_header = len(response_data).to_bytes(4, 'big')
            conn.sendall(response_header + response_data)

        except Exception as e:
            print(f"[NAMESPACE] Error handling client: {e}")
            error_response = json.dumps({"status": "error", "message": str(e)}).encode()
            error_header = len(error_response).to_bytes(4, 'big')
            try:
                conn.sendall(error_header + error_response)
            except:
                pass
        finally:
            conn.close()

    def start(self):
        """Start the Namespace server"""
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_socket.bind((self.host, self.port))
        server_socket.listen(5)
        
        datanode_count = len(self._get_datanodes())
        conn = database.get_db_connection()
        file_count = conn.execute("SELECT COUNT(id) FROM files WHERE status = 'completed'").fetchone()[0]
        conn.close()

        print(f"[NAMESPACE] Server started on {self.host}:{self.port}")
        print(f"[NAMESPACE] Registered DataNodes: {datanode_count}")
        print(f"[NAMESPACE] Tracked files: {file_count}")

        try:
            while True:
                conn, addr = server_socket.accept()
                client_thread = threading.Thread(
                    target=self.handle_client,
                    args=(conn, addr)
                )
                client_thread.daemon = True
                client_thread.start()
        except KeyboardInterrupt:
            print("\n[NAMESPACE] Shutting down...")
        finally:
            server_socket.close()

if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] in ['-h', '--help']:
        print(f"Usage: python {sys.argv[0]} [host] [port]")
        print(f"  host: Host/IP to bind on, use '0.0.0.0' for all interfaces (default: 0.0.0.0)")
        print(f"  port: Port to listen on (default: 9000)")
        print(f"\nExample: python {sys.argv[0]} 0.0.0.0 9000")
        sys.exit(0)
    
    host = sys.argv[1] if len(sys.argv) > 1 else '0.0.0.0'
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 9000
    
    namespace = NamespaceServer(host=host, port=port)
    namespace.start()