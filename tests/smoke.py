#!/usr/bin/env python3
"""Optional minimal smoke check; full integration tests are implemented in C."""
import socket
import sys

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8080
with socket.create_connection((host, port), timeout=3) as sock:
    sock.sendall(b"STATUS\n")
    print(sock.recv(4096).decode("utf-8", errors="replace"), end="")
