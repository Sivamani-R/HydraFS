import json
import struct
import socket

def send_message(sock, msg_dict):
    """Sends a JSON message over a socket with a 4-byte length prefix."""
    try:
        msg_bytes = json.dumps(msg_dict).encode('utf-8')
        # Prefix each message with a 4-byte length (network byte order)
        msg_len = struct.pack('!I', len(msg_bytes))
        sock.sendall(msg_len + msg_bytes)
        return True
    except Exception as e:
        return False

def receive_message(sock):
    """Receives a length-prefixed JSON message from a socket."""
    try:
        raw_msglen = recvall(sock, 4)
        if not raw_msglen:
            return None
        msglen = struct.unpack('!I', raw_msglen)[0]
        msg_bytes = recvall(sock, msglen)
        if not msg_bytes:
            return None
        return json.loads(msg_bytes.decode('utf-8'))
    except Exception as e:
        return None

def recvall(sock, n):
    """Helper function to recv n bytes or return None if EOF is hit"""
    data = bytearray()
    while len(data) < n:
        try:
            packet = sock.recv(n - len(data))
            if not packet:
                return None
            data.extend(packet)
        except Exception:
            return None
    return data

def request(host, port, msg_dict):
    """Convenience function to send a request and wait for a response."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.connect((host, port))
            send_message(s, msg_dict)
            return receive_message(s)
        except Exception as e:
            return {"status": "error", "message": str(e)}
