# HCL demo — C web voting prototype

The voter application and HTTP server are written in **C**. Python is used only for black-box automated tests. The browser UI and JSON API use SQLite transactions, password hashing (PBKDF2-HMAC-SHA256 via OpenSSL), one-vote-per-poll constraints, poll windows, region matching, admin poll/candidate setup, dashboards, and audit events.

## Build and run in Codespaces

Dependencies: GCC, pthreads, SQLite development headers/library, and OpenSSL development headers/library.

```sh
make clean
make
export VOTING_ADMIN_TOKEN='set-a-private-demo-token'
./web-server 8080
```

Open the forwarded **8080** port as a browser preview. Database defaults to `data/voting_demo.sqlite3`; set `VOTING_DB` to override. The initial poll is ID 1, with candidates C001–C006 in North/South/East/West, open from initialization for 24 hours. Admin can create polls/candidates from the page. Epoch seconds configure poll times.

For the presentation, use synthetic voter IDs such as `DEMO-ID-0001` and passwords of at least eight characters. The UI supports register, login, cast a ballot, admin poll/candidate creation, and a dashboard refreshed every five seconds. Region comparison ignores case/extra spaces. A voter can vote only for a candidate in their region and once per poll. Results unlock after poll close.

Run the existing C TCP tests plus Python black-box tests (Python is not the application):

```sh
make test
# or only the browser/API tests:
make test-web
```

## Demo scope and limitations

Identity and age are self-asserted; this is **not Aadhaar or government-ID verification**. The registration API rejects a 12-digit numeric ID and explicitly expects synthetic identifiers. Never enter real identity or voter data. The demo has no TLS, certified ballot secrecy, audited election cryptography, hardened admin deployment, multi-host high availability, or independent security certification. Concurrency and latency tests are small local demonstrations, not scalability guarantees. Do not expose it as a real voting service.

The existing terminal C server/client remain available via `./server` and `./client`; the browser UI is `./web-server`.
