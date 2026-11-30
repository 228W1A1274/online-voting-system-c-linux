#!/usr/bin/env python3
"""Deprecated compatibility entry point; application server is implemented in C."""
import os
import sys
print("The Python web application has been retired. Build and run the C server: make web-server && ./web-server 8080", file=sys.stderr)
sys.exit(2)
