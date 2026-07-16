# Quick Start: Setting Up VM as DataNode

## Your VM Details
- **IP Address:** `192.168.122.245` (from `ip a` output)
- **Interface:** `enp1s0`

## Step 1: Start Namespace Server

You need a namespace server running. You can run it on:
- **Option A:** Your host machine (the one running the VM)
- **Option B:** Another machine on the same network
- **Option C:** The same VM (for testing only)

### If running on Host Machine:
```bash
# On your host machine
cd /path/to/HydraFS
python namespace.py 0.0.0.0 9000
```

### If running on the VM itself (testing):
```bash
# On your VM
python namespace.py 0.0.0.0 9000
```

**Note:** The namespace server IP will be needed in the next step. If on host, find the host's IP. If on VM, use `192.168.122.245`.

## Step 2: Start DataNode on Your VM

On your VM terminal, run:

```bash
# Make sure you're in the HydraFS directory
cd ~/HydraFS

# Start DataNode
python datanode.py node1 8001 1024 192.168.122.245 9000 192.168.122.245
```

**Parameters explained:**
- `node1` - Unique identifier for this DataNode
- `8001` - Port this DataNode will listen on
- `1024` - Storage capacity in MB (1 GB)
- `192.168.122.245` - Namespace server IP (use your namespace server's IP)
- `9000` - Namespace server port
- `192.168.122.245` - This VM's IP address (for clients to connect)

## Step 3: Verify Connection

You should see output like:
```
[DATANODE node1] Successfully registered with Namespace.
[DATANODE node1] Server started on 0.0.0.0:8001
[DATANODE node1] Advertised IP: 192.168.122.245
[DATANODE node1] Available space: 1024.00 MB
```

## Step 4: Test with Client

On any machine (host, VM, or another machine), start the client:

```bash
python client.py 192.168.122.245 9000
```

Or if namespace is on a different machine, use that machine's IP:
```bash
python client.py <namespace_server_ip> 9000
```

## Common Scenarios

### Scenario 1: Namespace on Host, DataNode on VM
- **Host IP:** Find it with `ipconfig` (Windows) or `ip addr` (Linux/Mac)
- **VM IP:** `192.168.122.245`
- **DataNode command:**
  ```bash
  python datanode.py node1 8001 1024 <host_ip> 9000 192.168.122.245
  ```

### Scenario 2: Everything on VM (Testing)
- **Namespace:** `python namespace.py 0.0.0.0 9000`
- **DataNode:** `python datanode.py node1 8001 1024 192.168.122.245 9000 192.168.122.245`
- **Client:** `python client.py 192.168.122.245 9000`

## Troubleshooting

### If DataNode can't connect to Namespace:
1. Check namespace server is running
2. Verify the namespace IP address is correct
3. Check firewall: `sudo ufw allow 9000/tcp` (if using ufw)
4. Test connection: `nc -zv <namespace_ip> 9000`

### If you see "Connection refused":
- Make sure namespace server is bound to `0.0.0.0` (not `localhost`)
- Check firewall rules
- Verify IP addresses are correct

### To find Host Machine IP (if namespace is on host):
- **Windows Host:** Run `ipconfig` and look for the VM network adapter IP
- **Linux/Mac Host:** Run `ip addr` and look for the VM bridge interface (usually `virbr0` or similar)
