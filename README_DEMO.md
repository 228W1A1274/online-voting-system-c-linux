# HCL presentation demo — web voting prototype

This adds a browser-based, end-to-end **educational demo** alongside the C/TCP prototype. It uses only Python's standard library and SQLite; no external packages are required.

## Run in GitHub Codespaces

```bash
python3 web_demo.py
```

Open the forwarded port **8080** in a browser. `PORT` or `VOTING_PORT` can select another port. The SQLite database is `data/voting_demo.sqlite3` by default; set `VOTING_DB` to use another path. The default poll has six sample candidates and is open for one day after startup/initialization.

The web page supports demo voter registration, login, voting, a live-refreshing dashboard, and admin candidate/poll creation. The JSON endpoints are `/api/register`, `/api/login`, `/api/vote`, `/api/candidates`, `/api/dashboard`, `/api/admin/polls`, and `/api/admin/candidates`.

Demo admin token defaults to `demo-admin-change-me`. Set a different one before launch:

```bash
export VOTING_ADMIN_TOKEN='choose-a-local-demo-token'
python3 web_demo.py
```

Use synthetic voter IDs only. Registration stores a password hash (PBKDF2-HMAC-SHA256), age, and region. Region matching is case-insensitive, so `WEST` matches `West`. Candidate IDs are not voter IDs. A vote references a candidate ID, and each eligible voter can vote once per poll. Poll window, regional eligibility, candidate counts, turnout, per-region metrics, winner/runner-up (after close), audit events, concurrency counters, and SQLite integrity are represented in the demo.

Run automated tests:

```bash
python3 scripts/test_demo.py
```

## What this demo does not certify

Identity is self-asserted; there is no Aadhaar/ID-provider integration. This is not a real election system and is not safe for real voter data or elections. It has no TLS, hardened admin deployment, independent security review, certified ballot secrecy, multi-host high availability, production monitoring, or load-test guarantees. A small local concurrency test is not a scalability certification. The admin token's built-in default is for local demonstration only. Ballots are separated from voter participation records, but this design has not undergone a formal privacy/security audit. Use behind a trusted local Codespace preview only; do not expose it publicly.

The existing C/Linux TCP implementation remains available (`make`, `make test`) and is not replaced by this Python web demo.
