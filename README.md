# Online Voting System - C and Linux

A multi-user TCP client-server online voting prototype implemented with C networking concepts, POSIX threads, and Linux socket APIs.

> **Important:** This is an educational demonstration, not a production election system. Production elections require certified secure hardware, independent audits, identity verification, tampering-resistant storage, and strict legal compliance.

## Features

- TCP/IP client-server communication
- Threaded concurrent voting with mutex-protected state
- Aadhaar/ID and age eligibility validation
- One-vote-per-voter enforcement
- Region/constituency restrictions
- Configurable poll opening and closing times
- Candidate and poll management
- Real-time candidate and region statistics
- Voter turnout and concurrency metrics
- Winner/runner-up calculation
- Audit logging for authentication and vote actions
- Python registration, network, concurrency, timing, and load tests

## Build

Requirements:

```bash
sudo apt update
sudo apt install build-essential python3
```

Build with Make:

```bash
make
```

## Run

Start the server:

```bash
./server 8080
```

Run a client in another terminal:

```bash
./client 127.0.0.1 8080
```

Available commands:

```text
AUTH <voter_id> <age> <region>
CANDIDATES
STATUS
VOTE <candidate_id>
STATS
DASHBOARD
QUIT
```

Example:

```text
AUTH V001 21 North
CANDIDATES
VOTE C001
STATS
DASHBOARD
```

## API Protocol

Commands are line-based and text based for demonstration purposes:

- `AUTH <voter_id> <age> <region>`
- `CANDIDATES`
- `VOTE <candidate_id>`
- `STATUS`
- `STATS`
- `DASHBOARD`
- `QUIT`

Responses begin with:

- `OK <message>`
- `ERROR <message>`
- `RESULT <message>`

## Python Testing

Run all tests:

```bash
python3 tests/test_system.py
```

The test suite starts a server process on port 18080 and automatically validates registration, authentication, age checks, poll timing, region restrictions, duplicate votes, concurrent voting, candidate totals, turnout, and winner calculation.

## Architecture

```text
Python test/client applications
              |
              | TCP
              v
C socket server (listen/accept/thread per client)
              |
              v
POSIX mutex-protected in-memory state
              |
              v
Audit log file (data/audit.log)
```

State is in memory for this prototype. Restarting the server resets votes. The database consistency tests verify that the server's protected counters and per-voter records remain consistent within a process.

## Directories

```text
src/       C server and client source
include/   Shared headers
tests/     Python test suite
scripts/   Linux automation scripts
data/      Seed data and audit log
```
