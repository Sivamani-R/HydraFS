import os
import math
import sys
import base64
import shlex
import concurrent.futures
from network import request
# pyrefly: ignore [missing-import]
from rich.console import Console
from rich.table import Table
from rich.progress import Progress

class HydraClient:
    def __init__(self, nn_host, nn_port):
        self.nn_host = nn_host
        self.nn_port = nn_port
        self.console = Console()

    def _upload_chunk_to_dn(self, chunk_id, b64_data, dn_info):
        host = dn_info["host"]
        port = dn_info["port"]
        msg = {
            "command": "upload_chunk",
            "chunk_id": chunk_id,
            "data": b64_data
        }
        resp = request(host, port, msg)
        if resp and resp.get("status") == "ok":
            return True
        return False

    def upload_file(self, filepath):
        if not os.path.exists(filepath):
            self.console.print(f"[red]File {filepath} does not exist.[/red]")
            return

        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)

        self.console.print(f"[blue]Initializing upload of '{filename}' ({size} bytes)[/blue]")
        
        # Begin transaction
        resp = request(self.nn_host, self.nn_port, {
            "command": "begin_upload",
            "filename": filename,
            "filesize": size
        })

        if not resp or resp.get("status") != "ok":
            self.console.print(f"[red]Error starting upload: {resp.get('message', 'Network Error')}[/red]")
            return

        tid = resp["transaction_id"]
        file_id = resp.get("file_id")
        chunk_map = resp["chunk_map"]
        datanodes_info = resp["datanodes"]
        chunk_size = resp.get("chunk_size", 256 * 1024)
        num_chunks = len(chunk_map)

        success = True
        
        # Read and upload chunks
        with open(filepath, "rb") as f:
            with Progress() as progress:
                task = progress.add_task("[green]Uploading chunks...", total=num_chunks)
                
                # Order matters for deterministic chunk splitting
                chunk_ids = list(chunk_map.keys())
                
                with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                    futures = []
                    
                    for i, cid in enumerate(chunk_ids):
                        data = f.read(chunk_size)
                        if not data:
                            data = b"" # empty file case
                        b64_data = base64.b64encode(data).decode('utf-8')
                        
                        dn_names = chunk_map[cid]
                        # Upload to all replicas for this chunk
                        for dn in dn_names:
                            info = datanodes_info[dn]
                            # Start parallel upload
                            futures.append(executor.submit(self._upload_chunk_to_dn, cid, b64_data, info))
                    
                    # Wait for all uploads
                    for future in concurrent.futures.as_completed(futures):
                        try:
                            if not future.result():
                                success = False
                        except Exception:
                            success = False
                        progress.advance(task, 0.5) # simple advancement
                        
        if success:
            commit_resp = request(self.nn_host, self.nn_port, {
                "command": "commit_upload",
                "transaction_id": tid
            })
            if commit_resp and commit_resp.get("status") == "ok":
                self.console.print(f"[bold green]File '{filename}' uploaded successfully. Unique ID: {file_id}[/bold green]")
            else:
                self.console.print(f"[red]Failed to commit file '{filename}'[/red]")
        else:
            self.console.print("[red]Error during chunk upload. Aborting transaction and cleaning up...[/red]")
            request(self.nn_host, self.nn_port, {
                "command": "abort_upload",
                "transaction_id": tid
            })

    def _fetch_chunk(self, chunk_id, dns, datanodes_info):
        for dn in dns:
            if dn not in datanodes_info:
                continue
            host = datanodes_info[dn]["host"]
            port = datanodes_info[dn]["port"]
            resp = request(host, port, {
                "command": "download_chunk",
                "chunk_id": chunk_id
            })
            if resp and resp.get("status") == "ok":
                return base64.b64decode(resp["data"])
        raise Exception(f"Could not download chunk {chunk_id} - no active replica reachable.")

    def download_file(self, file_id, dest_path):
        resp = request(self.nn_host, self.nn_port, {
            "command": "get_file_info",
            "file_id": file_id
        })
        if not resp or resp.get("status") != "ok":
            self.console.print(f"[red]Error: {resp.get('message', 'Network Error')}[/red]")
            return

        chunks = resp["chunks"]
        filename = resp.get("filename", dest_path)
        chunk_locations = resp["chunk_locations"]
        datanodes_info = resp["datanodes"]
        
        self.console.print(f"[blue]Downloading '{filename}' ({len(chunks)} chunks)...[/blue]")

        try:
            with open(dest_path, "wb") as f:
                with Progress() as progress:
                    task = progress.add_task("[cyan]Downloading chunks...", total=len(chunks))
                    
                    # Parallel fetching could cause out-of-order writes, 
                    # so we fetch and write sequentially for simplicity and correctness
                    # but we could use concurrent futures and stitch them.
                    # Given the heavy work is in the client, let's stitch in memory before writing.
                    # If very large, write progressively. 
                    # Sequential is safer for simple implementation.
                    for cid in chunks:
                        dns = chunk_locations.get(cid, [])
                        data = self._fetch_chunk(cid, dns, datanodes_info)
                        f.write(data)
                        progress.advance(task)
                        
            self.console.print(f"[bold green]File downloaded to {dest_path}[/bold green]")
        except Exception as e:
            self.console.print(f"[red]Download failed: {e}[/red]")

    def list_files(self):
        resp = request(self.nn_host, self.nn_port, {"command": "list_files"})
        if not resp or resp.get("status") != "ok":
            self.console.print("[red]Failed to list files.[/red]")
            return
            
        files = resp.get("files", [])
        if not files:
            self.console.print("[yellow]No files in HydraFS.[/yellow]")
            return
            
        table = Table(title="HydraFS Files")
        table.add_column("File ID", style="magenta", no_wrap=True)
        table.add_column("Filename", style="cyan", no_wrap=True)
        for f in files:
            table.add_row(f["id"], f["name"])
            
        self.console.print(table)

    def delete_file(self, file_id):
        resp = request(self.nn_host, self.nn_port, {
            "command": "delete_file",
            "file_id": file_id
        })
        if resp and resp.get("status") == "ok":
            self.console.print(f"[green]File with ID '{file_id}' deleted.[/green]")
        else:
            self.console.print(f"[red]Error: {resp.get('message', 'Unknown Error')}[/red]")

    def rename_file(self, file_id, new_name):
        resp = request(self.nn_host, self.nn_port, {
            "command": "rename_file",
            "file_id": file_id,
            "new_name": new_name
        })
        if resp and resp.get("status") == "ok":
            self.console.print(f"[green]File renamed to '{new_name}'.[/green]")
        else:
            self.console.print(f"[red]Error: {resp.get('message', 'Unknown Error')}[/red]")
            
    def set_config(self, key, value):
        resp = request(self.nn_host, self.nn_port, {
            "command": "set_config",
            "key": key,
            "value": value
        })
        if resp and resp.get("status") == "ok":
            self.console.print(f"[green]{resp['message']}[/green]")
        else:
            self.console.print(f"[red]Error: {resp.get('message', 'Unknown Error')}[/red]")


def start_client():
    nn_host = input("Enter NameNode IP [127.0.0.1]: ").strip() or "127.0.0.1"
    nn_port = input("Enter NameNode Port [5000]: ").strip()
    nn_port = int(nn_port) if nn_port else 5000
    
    client = HydraClient(nn_host, nn_port)
    console = Console()
    
    while True:
        try:
            raw_input = console.input("[bold magenta]Hydra>[/bold magenta] ").strip()
            if not raw_input:
                continue
                
            try:
                cmd_input = shlex.split(raw_input)
            except ValueError as e:
                console.print(f"[red]Error parsing command: {e}[/red]")
                continue
                
            if not cmd_input:
                continue
                
            cmd = cmd_input[0].lower()
            args = cmd_input[1:]
            
            if cmd in ("exit", "quit"):
                break
            elif cmd == "clear":
                import os
                os.system('cls' if os.name == 'nt' else 'clear')
                continue
            elif cmd == "upload" and len(args) == 1:
                client.upload_file(args[0])
            elif cmd == "download" and len(args) == 2:
                client.download_file(args[0], args[1])
            elif cmd == "list":
                client.list_files()
            elif cmd == "delete" and len(args) == 1:
                client.delete_file(args[0])
            elif cmd == "rename" and len(args) == 2:
                client.rename_file(args[0], args[1])
            elif cmd == "setconfig" and len(args) == 2:
                client.set_config(args[0], args[1])
            elif cmd == "help":
                console.print("Available commands:")
                console.print("  [green]upload[/green]    <file_path>              (e.g., upload \"/home/user/my video.mp4\")")
                console.print("  [green]download[/green]  <file_id> <dest_path>    (e.g., download \"abc12345\" \"./downloaded.mp4\")")
                console.print("  [green]list[/green]                               (Lists all files and IDs)")
                console.print("  [green]delete[/green]    <file_id>                (e.g., delete \"abc12345\")")
                console.print("  [green]rename[/green]    <file_id> <new_name>     (e.g., rename \"abc12345\" \"new_name.mp4\")")
                console.print("  [green]setconfig[/green] <key> <value>            (e.g., setconfig chunk_size 524288, setconfig replication_factor 3)")
                console.print("  [green]clear[/green]                               (Clear terminal output)")
                console.print("  [green]exit[/green]                                (Exit the client)")
            else:
                console.print("[yellow]Invalid command or arguments. Type 'help' for usage.[/yellow]")
        except KeyboardInterrupt:
            break