# Linux Networking Concepts Used

- IPv4 TCP socket lifecycle: `socket`, `setsockopt`, `bind`, `listen`, `accept`, `connect`, `send`, and `recv`.
- Per-connection pthreads with detached thread cleanup.
- Mutexes protect shared voter records, candidate counts, totals, and active/peak connection metrics.
- Append-only, file-backed records are synchronized with `fsync` before a successful vote response.
- SIGINT/SIGTERM handling provides graceful accept-loop shutdown.
- Python's standard-library socket client exercises the line-oriented TCP protocol.

Compile with `make`; run `make test`.
