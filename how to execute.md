# HydraFS - Execution Guide

## Requirements
Python 3.8+ is required. The only external dependency used is `rich` for the CLI interface.
Install it using:
```bash
pip install rich
```

## Running the Application
We have created a centralized entry point `main.py` that allows you to start any component of the system.

```bash
python main.py
```

Upon running, you will be prompted to select which module to start:
1. **NameNode**: Starts the centralized metadata server.
2. **DataNode**: Starts a storage server. It will ask for its name, port, and the NameNode IP.
3. **Client**: Starts the rich CLI client to interact with the file system.

### Expected Workflow to test locally:

1. **Start the NameNode**:
   - Open a terminal and run `python main.py`.
   - Select `1` for NameNode.
   - It will start on the default port `5000`.

2. **Start DataNodes** (Open new terminal windows for each DataNode):
   - Run `python main.py`.
   - Select `2` for DataNode.
   - Enter details, e.g., Name: `DN1`, Port: `5001`, NameNode Host: `127.0.0.1`, NameNode Port: `5000`.
   - Start another DataNode, e.g., Name: `DN2`, Port: `5002`.
   - Start another DataNode, e.g., Name: `DN3`, Port: `5003`.
   - *Note: To test replication properly, starting at least 2 or 3 DataNodes is recommended.*

3. **Start the Client**:
   - Open another terminal and run `python main.py`.
   - Select `3` for Client.
   - Use the interactive menu to:
     - `upload <file>`
     - `download <file>`
     - `list`
     - `delete <file>`
     - `rename <old_name> <new_name>`

### Concepts
- **Heartbeats**: DataNodes periodically ping the NameNode to prove they are alive.
- **Replication**: Chunks of a file are replicated across available DataNodes.
- **ACID Transactions**: Uploads are transactional. If a failure occurs during upload, the NameNode will discard the partial metadata and instruct DataNodes to delete the orphaned chunks, preventing partial files.
