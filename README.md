# HydraFS

A robust, fault-tolerant distributed file system implementation with a centralized metadata coordinator and distributed storage nodes. The project includes a rich Command Line Interface (CLI) client for performing file operations across a network.

![Architecture Diagram](architecture.png)

## System Architecture

HydraFS follows a centralized metadata and distributed data architecture, comparable to HDFS (Hadoop Distributed File System). 

The system consists of three primary components:

* **NameNode**: The central metadata coordinator acting as the single source of truth. It tracks file namespaces, directory structures, and maps files to their distributed chunks. It is responsible for handling ACID-compliant operations, ensuring that files are only made visible when completely and successfully uploaded.
* **DataNodes**: Distributed storage servers responsible for storing the actual file block data (chunks). DataNodes handle read and write operations directed by the NameNode and periodically send heartbeats to the NameNode to prove they are operational.
* **Client**: A robust terminal-user-interface (TUI) application built to interact with the NameNode for metadata and directly with DataNodes for file transfers.

### Core Concepts

* **Heartbeats**: DataNodes periodically ping the NameNode. If a DataNode fails to send a heartbeat within a predefined interval, the NameNode marks it as dead and handles re-replication of its chunks.
* **Replication**: Chunks of a single file are automatically replicated across multiple available DataNodes to ensure fault tolerance.
* **ACID Transactions**: Uploads are transactional. If a failure occurs during an upload (e.g., node crash or network failure), the NameNode will discard the partial metadata and instruct DataNodes to delete orphaned chunks, preventing partial or corrupted files from being visible.

## Features

* **Distributed Storage**: Files are split into chunks and distributed across multiple DataNodes.
* **Fault Tolerance**: Automatic replication of chunks ensures continuous availability even during DataNode failures.
* **ACID Guarantee**: Transactional file uploads to prevent data corruption.
* **Rich CLI Client**: Modern terminal interface for standard file operations (upload, download, list, delete, rename).
* **Dynamic Configuration**: Support for dynamic chunk size and replication factors.
* **Network Support**: Seamlessly works locally or distributed across multiple machines on the network.

## Quick Start

### Installation

1. Ensure Python 3.8 or higher is installed on your system.
2. Install the required dependencies:

```bash
pip install -r requirements.txt
```
*(The primary external dependency is `rich` for the CLI interface).*

### Running the Application

HydraFS uses a centralized entry point `main.py` that allows you to initialize any component of the system.

```bash
python main.py
```

Upon execution, an interactive menu will prompt you to select the module to start:
1. **NameNode**
2. **DataNode**
3. **Client**

### Local Testing Workflow

To simulate the distributed environment locally, follow these steps in separate terminal windows:

**1. Start the NameNode:**
* Run `python main.py`
* Select `1` (NameNode). It will start on the default port `5000`.

**2. Start the DataNodes:**
* Run `python main.py`
* Select `2` (DataNode).
* When prompted, enter a unique name and port, and the NameNode address.
* Examples:
  * Node 1 -> Name: `DN1`, Port: `5001`, NameNode: `127.0.0.1:5000`
  * Node 2 -> Name: `DN2`, Port: `5002`, NameNode: `127.0.0.1:5000`
  * Node 3 -> Name: `DN3`, Port: `5003`, NameNode: `127.0.0.1:5000`
* *Note: To test replication, starting at least 3 DataNodes is recommended.*

**3. Start the Client:**
* Run `python main.py`
* Select `3` (Client).
* Use the interactive instructions to `upload`, `download`, `list`, or `delete` files within the distributed cluster.

## Components Breakdown

* `main.py` - Central application entry point.
* `namenode.py` - Namespace server / mapping and metadata coordinator.
* `datanode.py` - DataNode server for physical chunk storage.
* `client.py` - Interacts with NameNode and DataNodes for user operations.
* `network.py` - Core network abstraction layer handling socket communication.

## Contributions

Open-source contributions are always welcome. Please refer to standard fork-and-pull processes if you would like to contribute.
