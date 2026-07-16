# HydraFS Network Setup Guide

This guide explains how to set up HydraFS across multiple machines on the same network.

## Prerequisites

1. All machines must be on the same network (same LAN/WiFi)
2. Python 3.x installed on all machines
3. Firewall configured to allow connections on required ports
4. Know the IP addresses of all machines

## Step 1: Find IP Addresses

On each machine, find its IP address:

**Linux/Mac:**
```bash
ip addr show        # Linux
ifconfig            # Mac/Linux (older)
hostname -I         # Linux (quick)
```

**Windows:**
```cmd
ipconfig
```

Look for your network interface (usually `eth0`, `wlan0`, or `Wi-Fi`) and note the IPv4 address (e.g., `192.168.1.50`).

## Step 2: Configure Firewall

Allow connections on the required ports:

**Namespace Server:** Port 9000
**DataNodes:** Ports 8001, 8002, 8003, etc. (one per DataNode)

**Linux (ufw):**
```bash
sudo ufw allow 9000/tcp    # Namespace
sudo ufw allow 8001/tcp    # DataNode 1
sudo ufw allow 8002/tcp    # DataNode 2
# ... add more ports as needed
```

**Linux (firewalld):**
```bash
sudo firewall-cmd --permanent --add-port=9000/tcp
sudo firewall-cmd --permanent --add-port=8001/tcp
sudo firewall-cmd --reload
```

**Windows:**
- Open Windows Defender Firewall
- Add inbound rules for ports 9000, 8001, 8002, etc.

## Step 3: Setup Architecture

### Example Network Setup

```
Machine 1 (192.168.1.100):  Namespace Server
Machine 2 (192.168.1.50):   DataNode 1
Machine 3 (192.168.1.51):   DataNode 2
Machine 4 (192.168.1.52):   DataNode 3
Machine 5 (192.168.1.60):   Client (TUI)
```

## Step 4: Start Namespace Server

**On Machine 1 (192.168.1.100):**

```bash
# Navigate to HydraFS directory
cd /path/to/HydraFS

# Start namespace server (bind to all interfaces)
python namespace.py 0.0.0.0 9000
```

You should see:
```
[NAMESPACE] Server started on 0.0.0.0:9000
[NAMESPACE] Registered DataNodes: 0
[NAMESPACE] Tracked files: 0
```

**Important:** Use `0.0.0.0` to bind to all network interfaces, allowing connections from other machines.

## Step 5: Start DataNodes

**On Machine 2 (192.168.1.50):**

```bash
cd /path/to/HydraFS

# Start DataNode 1
python datanode.py node1 8001 2048 192.168.1.100 9000 192.168.1.50
```

Parameters:
- `node1` - Unique node identifier
- `8001` - Port for this DataNode
- `2048` - Storage capacity in MB
- `192.168.1.100` - Namespace server IP
- `9000` - Namespace server port
- `192.168.1.50` - This machine's IP (for clients to connect)

**On Machine 3 (192.168.1.51):**

```bash
python datanode.py node2 8001 2048 192.168.1.100 9000 192.168.1.51
```

**On Machine 4 (192.168.1.52):**

```bash
python datanode.py node3 8001 2048 192.168.1.100 9000 192.168.1.52
```

Each DataNode should show:
```
[DATANODE node1] Successfully registered with Namespace.
[DATANODE node1] Server started on 0.0.0.0:8001
[DATANODE node1] Advertised IP: 192.168.1.50
[DATANODE node1] Available space: 2048.00 MB
```

## Step 6: Start Client (TUI)

**On Machine 5 (192.168.1.60) or any machine:**

```bash
cd /path/to/HydraFS

# Start client TUI, connecting to namespace server
python client.py 192.168.1.100 9000
```

The TUI will launch and you can:
- List files
- Upload files
- Download files
- Delete files

## Complete Example Setup

### Terminal 1 - Machine 1 (Namespace Server)
```bash
python namespace.py 0.0.0.0 9000
```

### Terminal 2 - Machine 2 (DataNode 1)
```bash
python datanode.py node1 8001 2048 192.168.1.100 9000 192.168.1.50
```

### Terminal 3 - Machine 3 (DataNode 2)
```bash
python datanode.py node2 8001 2048 192.168.1.100 9000 192.168.1.51
```

### Terminal 4 - Machine 4 (DataNode 3)
```bash
python datanode.py node3 8001 2048 192.168.1.100 9000 192.168.1.52
```

### Terminal 5 - Machine 5 (Client)
```bash
python client.py 192.168.1.100 9000
```

## Quick Reference: Command Syntax

### Namespace Server
```bash
python namespace.py [bind_host] [port]
# Example: python namespace.py 0.0.0.0 9000
```

### DataNode
```bash
python datanode.py <node_id> [port] [capacity_mb] [namespace_host] [namespace_port] [advertised_ip]
# Example: python datanode.py node1 8001 2048 192.168.1.100 9000 192.168.1.50
```

### Client
```bash
python client.py [namespace_host] [namespace_port]
# Example: python client.py 192.168.1.100 9000
```

## Troubleshooting

### 1. Connection Refused

**Problem:** Cannot connect to namespace server or DataNode

**Solutions:**
- Check firewall rules (ports must be open)
- Verify IP addresses are correct
- Ensure namespace server is running
- Check if namespace server is bound to `0.0.0.0` (not just `localhost`)

### 2. DataNode Registration Fails

**Problem:** DataNode cannot register with namespace

**Solutions:**
- Verify namespace server IP and port are correct
- Check network connectivity: `ping 192.168.1.100`
- Ensure namespace server is running
- Check firewall allows connections on port 9000

### 3. Client Cannot Connect

**Problem:** Client TUI cannot connect to namespace

**Solutions:**
- Verify namespace server IP and port
- Test connection: `telnet 192.168.1.100 9000` (or `nc 192.168.1.100 9000`)
- Check if namespace server is accessible from client machine
- Ensure namespace server is bound to `0.0.0.0`

### 4. Files Not Uploading/Downloading

**Problem:** Operations fail after connecting

**Solutions:**
- Check DataNode logs for errors
- Verify DataNodes are registered (check namespace logs)
- Ensure DataNodes are accessible from client machine
- Check firewall allows connections to DataNode ports (8001, 8002, etc.)

### 5. IP Address Detection Issues

**Problem:** DataNode shows wrong IP address

**Solutions:**
- Explicitly specify `advertised_ip` parameter
- Use the actual IP address of the machine (not `127.0.0.1` or `localhost`)

## Testing Network Connectivity

**From any machine, test connection to namespace:**
```bash
# Linux/Mac
nc -zv 192.168.1.100 9000
telnet 192.168.1.100 9000

# Windows
Test-NetConnection -ComputerName 192.168.1.100 -Port 9000
```

**Test DataNode connection:**
```bash
nc -zv 192.168.1.50 8001
```

## Network Architecture Tips

1. **Single Namespace Server:** Only one namespace server should run at a time
2. **Multiple DataNodes:** You can run as many DataNodes as needed
3. **Multiple Clients:** Any number of clients can connect simultaneously
4. **Same Machine:** You can run namespace, datanodes, and client on the same machine for testing

## Security Considerations

- Currently, HydraFS has no authentication - anyone on the network can connect
- Consider using VPN or private network for production
- Firewall rules should restrict access to trusted machines only
- For production, add authentication and encryption

## Example: All on Same Machine (Testing)

For testing, you can run everything on one machine:

```bash
# Terminal 1 - Namespace
python namespace.py 0.0.0.0 9000

# Terminal 2 - DataNode 1
python datanode.py node1 8001 1024 localhost 9000 localhost

# Terminal 3 - DataNode 2
python datanode.py node2 8002 1024 localhost 9000 localhost

# Terminal 4 - Client
python client.py localhost 9000
```

## Next Steps

1. Start with a single DataNode to test connectivity
2. Add more DataNodes once basic setup works
3. Test file upload/download operations
4. Monitor logs on all machines for errors
5. Scale up as needed
