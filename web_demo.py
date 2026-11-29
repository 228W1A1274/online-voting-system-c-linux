#!/usr/bin/env python3
"""Local-only educational voting demo. Not for real elections.

Uses SQLite transactions and an HTTP/JSON API with a small browser UI. Voter
identity is self-asserted; no Aadhaar/government identity verification exists.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DB_PATH = os.environ.get("VOTING_DB", "data/voting_demo.sqlite3")
ADMIN_TOKEN = os.environ.get("VOTING_ADMIN_TOKEN", "demo-admin-change-me")
SESSION_TTL = 8 * 60 * 60
PBKDF2_ROUNDS = 180_000

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS polls(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
 opens_at INTEGER NOT NULL, closes_at INTEGER NOT NULL,
 created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS voters(
 voter_id TEXT PRIMARY KEY, age INTEGER NOT NULL CHECK(age BETWEEN 0 AND 120),
 region TEXT NOT NULL, salt BLOB NOT NULL, password_hash BLOB NOT NULL,
 created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS candidates(
 id TEXT PRIMARY KEY, poll_id INTEGER NOT NULL REFERENCES polls(id),
 name TEXT NOT NULL, region TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS participation(
 poll_id INTEGER NOT NULL REFERENCES polls(id),
 voter_id TEXT NOT NULL REFERENCES voters(voter_id), cast_at INTEGER NOT NULL,
 PRIMARY KEY(poll_id,voter_id)
);
-- Ballots intentionally do not contain a voter ID; participation separately
-- enforces one ballot per voter/poll. This is a demo, not certified secrecy.
CREATE TABLE IF NOT EXISTS ballots(
 receipt TEXT PRIMARY KEY, poll_id INTEGER NOT NULL REFERENCES polls(id),
 candidate_id TEXT NOT NULL REFERENCES candidates(id), cast_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS audit(
 id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
 event TEXT NOT NULL, subject TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metrics(key TEXT PRIMARY KEY, value INTEGER NOT NULL);
INSERT OR IGNORE INTO metrics(key,value) VALUES('peak_sessions',0);
"""


def connect_db(path: str | None = None) -> sqlite3.Connection:
    db = sqlite3.connect(path or DB_PATH, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=15000")
    return db


def initialize(path: str | None = None) -> None:
    db_path = path or DB_PATH
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    db = connect_db(db_path)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    if db.execute("SELECT 1 FROM polls LIMIT 1").fetchone() is None:
        now = int(time.time())
        cur = db.execute("INSERT INTO polls(name,opens_at,closes_at,created_at) VALUES(?,?,?,?)",
                         ("Demo General Poll", now - 60, now + 86400, now))
        poll = cur.lastrowid
        for cid, name, region in [
            ("C001", "Aarav Sharma", "North"), ("C002", "Meera Nair", "North"),
            ("C003", "Rohan Gupta", "South"), ("C004", "Isha Verma", "South"),
            ("C005", "Karan Singh", "East"), ("C006", "Ananya Das", "West")]:
            db.execute("INSERT OR IGNORE INTO candidates(id,poll_id,name,region,created_at) VALUES(?,?,?,?,?)",
                       (cid, poll, name, region, now))
    db.close()


def audit(db: sqlite3.Connection, event: str, subject: str, detail: str = "-") -> None:
    db.execute("INSERT INTO audit(at,event,subject,detail) VALUES(?,?,?,?)",
               (int(time.time()), event, subject[:100], detail[:200]))


def region_key(value: str) -> str:
    return " ".join(value.strip().split()).casefold()


HTML = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Online Voting Demo</title>
<style>body{font:16px system-ui;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#172033}header,.card{background:#f3f6fb;padding:1rem 1.2rem;border-radius:12px;margin:1rem 0}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:1rem}.card{margin:0}input,button{padding:.65rem;margin:.25rem;max-width:95%}button{cursor:pointer;background:#1457b8;color:white;border:0;border-radius:6px}pre{white-space:pre-wrap;overflow-wrap:anywhere}.warn{color:#8a3100;font-weight:600}</style></head><body>
<header><h1>Online Voting System — Demo</h1><p class="warn">Educational prototype only. Identity is self-asserted; not for real elections.</p><label>Poll ID <input id="poll" type="number" value="1"></label><button onclick="refresh()">Refresh dashboard</button></header>
<section><div class="card"><h2>Voter registration</h2><form id="reg"><input name="voter_id" placeholder="Demo voter ID" required><input name="age" type="number" min="0" max="120" placeholder="Age" required><input name="region" placeholder="Region (e.g. West)" required><input name="password" type="password" placeholder="Password" required><button>Register</button></form></div>
<div class="card"><h2>Login</h2><form id="login"><input name="voter_id" placeholder="Voter ID" required><input name="password" type="password" placeholder="Password" required><button>Login</button></form><p id="session">Not logged in</p></div>
<div class="card"><h2>Cast ballot</h2><p>Candidate must belong to your registered region.</p><form id="vote"><input name="candidate_id" placeholder="Candidate ID, e.g. C006" required><button>Vote once</button></form></div>
<div class="card"><h2>Admin — demo only</h2><input id="admin" type="password" placeholder="Admin token (env VOTING_ADMIN_TOKEN)"><form id="candidate"><input name="id" placeholder="Candidate ID" required><input name="name" placeholder="Candidate name" required><input name="region" placeholder="Region" required><button>Add candidate</button></form><form id="newpoll"><input name="name" placeholder="Poll name" required><input name="opens_at" type="number" placeholder="Open epoch seconds" required><input name="closes_at" type="number" placeholder="Close epoch seconds" required><button>Create poll</button></form></div></section>
<div class="card"><h2>Dashboard / candidate & region statistics</h2><pre id="out">Loading…</pre></div>
<script>
let token='';const poll=()=>Number(document.querySelector('#poll').value);const out=document.querySelector('#out');
async function api(path,body=null,admin=false){let h={'Content-Type':'application/json'};if(token)h.Authorization='Bearer '+token;if(admin)h['X-Admin-Token']=document.querySelector('#admin').value;let r=await fetch(path,{method:body?'POST':'GET',headers:h,body:body?JSON.stringify(body):undefined});let j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j}
async function refresh(){try{out.textContent=JSON.stringify(await api('/api/dashboard?poll_id='+poll()),null,2)}catch(e){out.textContent=e.message}}
async function form(id,route,admin=false,extra=()=>({})){document.querySelector(id).onsubmit=async e=>{e.preventDefault();let d=Object.fromEntries(new FormData(e.target));Object.assign(d,extra());try{let x=await api(route,d,admin);alert(JSON.stringify(x));if(route.endsWith('/login')){token=x.token;document.querySelector('#session').textContent='Logged in as '+x.voter_id}await refresh()}catch(x){alert(x.message)}}}
form('#reg','/api/register');form('#login','/api/login');form('#vote','/api/vote',false,()=>({poll_id:poll()}));form('#candidate','/api/admin/candidates',true,()=>({poll_id:poll()}));form('#newpoll','/api/admin/polls',true);refresh();setInterval(refresh,5000);
</script></body></html>'''


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, db_path=None):
        self.db_path = db_path or DB_PATH
        self.session_lock = threading.Lock()
        self.sessions: dict[str, tuple[str, float]] = {}
        self.active_requests = 0
        self.peak_requests = 0
        super().__init__(address, handler)

    def session_stats(self) -> tuple[int, int]:
        now = time.time()
        with self.session_lock:
            expired = [key for key, (_, deadline) in self.sessions.items() if deadline <= now]
            for key in expired:
                self.sessions.pop(key, None)
            active = len(self.sessions)
            return active, self.peak_requests


class Handler(BaseHTTPRequestHandler):
    server: DemoServer
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # Avoid writing credentials or request bodies to terminal logs.
        super().log_message(fmt, *args)

    def _json(self, status: int, value: dict) -> None:
        data = json.dumps(value, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        size = int(self.headers.get("Content-Length", "0"))
        if size < 0 or size > 65536:
            raise ValueError("Request body too large")
        obj = json.loads(self.rfile.read(size) or b"{}")
        if not isinstance(obj, dict):
            raise ValueError("JSON object required")
        return obj

    def _db(self):
        return connect_db(self.server.db_path)

    def _admin(self) -> bool:
        return hmac.compare_digest(self.headers.get("X-Admin-Token", ""), ADMIN_TOKEN)

    def _voter(self) -> str | None:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        key = header[7:]
        with self.server.session_lock:
            entry = self.server.sessions.get(key)
            if not entry or entry[1] <= time.time():
                self.server.sessions.pop(key, None)
                return None
            self.server.sessions[key] = (entry[0], time.time() + SESSION_TTL)
            return entry[0]

    def _route(self):
        with self.server.session_lock:
            self.server.active_requests += 1
            self.server.peak_requests = max(self.server.peak_requests, self.server.active_requests)
        try:
            if self.path == "/" or self.path.startswith("/?"):
                data = HTML.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if self.path.startswith("/api/"):
                self._api()
            else:
                self._json(404, {"error": "Not found"})
        except (ValueError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
        except sqlite3.IntegrityError as exc:
            self._json(409, {"error": "Conflict: duplicate or invalid related record", "detail": str(exc)})
        except sqlite3.Error:
            self._json(503, {"error": "Database temporarily unavailable"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self._json(500, {"error": "Internal server error"})
        finally:
            with self.server.session_lock:
                self.server.active_requests -= 1

    do_GET = _route
    do_POST = _route

    def _api(self):
        parsed = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        db = self._db()
        try:
            if self.command == "GET" and parsed.path == "/api/candidates":
                poll_id = int(query.get("poll_id", ["1"])[0])
                rows = db.execute("SELECT id,name,region FROM candidates WHERE poll_id=? ORDER BY id", (poll_id,)).fetchall()
                self._json(200, {"candidates": [dict(r) for r in rows]}); return
            if self.command == "GET" and parsed.path == "/api/dashboard":
                poll_id = int(query.get("poll_id", ["1"])[0])
                now = int(time.time())
                polls = db.execute("SELECT * FROM polls ORDER BY id").fetchall()
                poll = db.execute("SELECT * FROM polls WHERE id=?", (poll_id,)).fetchone()
                if not poll:
                    self._json(404, {"error": "Poll not found"}); return
                active, peak_sessions = self.server.session_stats()
                active_polls = sum(p["opens_at"] <= now <= p["closes_at"] for p in polls)
                total_voters = db.execute("SELECT COUNT(*) FROM voters").fetchone()[0]
                votes = db.execute("SELECT COUNT(*) FROM ballots WHERE poll_id=?", (poll_id,)).fetchone()[0]
                eligible = db.execute("SELECT COUNT(*) FROM voters v WHERE EXISTS(SELECT 1 FROM candidates c WHERE c.poll_id=? AND lower(c.region)=lower(v.region))", (poll_id,)).fetchone()[0]
                candidate_rows = db.execute("SELECT c.id,c.name,c.region,COUNT(b.receipt) votes FROM candidates c LEFT JOIN ballots b ON b.candidate_id=c.id AND b.poll_id=c.poll_id WHERE c.poll_id=? GROUP BY c.id ORDER BY votes DESC,c.id", (poll_id,)).fetchall()
                region_rows = db.execute("SELECT v.region,COUNT(DISTINCT v.voter_id) registered,COUNT(DISTINCT p.voter_id) voted FROM voters v LEFT JOIN participation p ON p.voter_id=v.voter_id AND p.poll_id=? GROUP BY v.region ORDER BY v.region", (poll_id,)).fetchall()
                candidate_regions = db.execute("SELECT c.region,COUNT(DISTINCT c.id) candidates,COUNT(b.receipt) votes FROM candidates c LEFT JOIN ballots b ON b.candidate_id=c.id AND b.poll_id=c.poll_id WHERE c.poll_id=? GROUP BY c.region ORDER BY c.region", (poll_id,)).fetchall()
                closed = now > poll["closes_at"]
                candidates_out = [dict(r) for r in candidate_rows]
                results = {"winner": candidates_out[0] if closed and candidates_out and candidates_out[0]["votes"] > 0 else None,
                           "runner_up": candidates_out[1] if closed and len(candidates_out) > 1 else None,
                           "losers": candidates_out[2:] if closed else []}
                self._json(200, {"poll": dict(poll), "total_polls": len(polls), "active_polls": active_polls,
                    "closed_polls": sum(p["closes_at"] < now for p in polls), "total_candidates": len(candidates_out),
                    "total_registered_voters": total_voters, "eligible_voters_in_regions": eligible,
                    "total_votes_cast": votes, "turnout_percent": round(100 * votes / eligible, 2) if eligible else 0.0,
                    "current_authenticated_sessions": active, "peak_concurrent_requests": self.server.peak_requests,
                    "candidates": candidates_out, "region_voter_statistics": [dict(r) for r in region_rows],
                    "region_candidate_statistics": [dict(r) for r in candidate_regions], "results": results,
                    "results_available": closed, "identity_verification": "self-asserted demo only"}); return
            if self.command != "POST":
                self._json(405, {"error": "Method not allowed"}); return
            body = self._body()
            if parsed.path == "/api/register":
                voter = str(body.get("voter_id", "")).strip()
                region = str(body.get("region", "")).strip()
                password = str(body.get("password", ""))
                age = int(body.get("age", -1))
                if not voter or len(voter) > 64 or not region or len(region) > 64 or not password or len(password) < 8 or age < 0 or age > 120:
                    self._json(400, {"error": "Provide voter ID, region, age 0-120, and password of at least 8 characters"}); return
                salt = secrets.token_bytes(16)
                digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT INTO voters(voter_id,age,region,salt,password_hash,created_at) VALUES(?,?,?,?,?,?)",
                           (voter, age, region, salt, digest, int(time.time())))
                audit(db, "registration", voter, "identity_self_asserted")
                db.commit()
                self._json(201, {"registered": True, "voter_id": voter, "eligible_by_age": age >= 18, "identity_verified": False}); return
            if parsed.path == "/api/login":
                voter = str(body.get("voter_id", "")).strip()
                password = str(body.get("password", ""))
                row = db.execute("SELECT age,salt,password_hash FROM voters WHERE voter_id=?", (voter,)).fetchone()
                valid = False
                if row:
                    candidate_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), row["salt"], PBKDF2_ROUNDS)
                    valid = hmac.compare_digest(candidate_hash, row["password_hash"])
                if not valid or row["age"] < 18:
                    audit(db, "login_failed", voter or "unknown", "invalid_credentials_or_underage")
                    self._json(401, {"error": "Invalid credentials or voter is under 18"}); return
                token = secrets.token_urlsafe(32)
                with self.server.session_lock:
                    self.server.sessions[token] = (voter, time.time() + SESSION_TTL)
                    active = len(self.server.sessions)
                    self.server.peak_requests = max(self.server.peak_requests, active)
                audit(db, "login_success", voter)
                self._json(200, {"token": token, "voter_id": voter, "expires_in_seconds": SESSION_TTL}); return
            if parsed.path == "/api/admin/polls":
                if not self._admin():
                    self._json(403, {"error": "Admin token required"}); return
                name = str(body.get("name", "")).strip()
                opens, closes = int(body.get("opens_at", 0)), int(body.get("closes_at", 0))
                if not name or closes <= opens:
                    self._json(400, {"error": "Poll needs a name and close time after open time"}); return
                cur = db.execute("INSERT INTO polls(name,opens_at,closes_at,created_at) VALUES(?,?,?,?)", (name, opens, closes, int(time.time())))
                audit(db, "poll_created", "admin", f"poll={cur.lastrowid}")
                self._json(201, {"poll_id": cur.lastrowid}); return
            if parsed.path == "/api/admin/candidates":
                if not self._admin():
                    self._json(403, {"error": "Admin token required"}); return
                cid, name, region = (str(body.get(k, "")).strip() for k in ("id", "name", "region"))
                poll_id = int(body.get("poll_id", 1))
                if not cid or len(cid) > 64 or not name or len(name) > 100 or not region or len(region) > 64:
                    self._json(400, {"error": "Candidate ID, name, and region are required"}); return
                db.execute("INSERT INTO candidates(id,poll_id,name,region,created_at) VALUES(?,?,?,?,?)", (cid, poll_id, name, region, int(time.time())))
                audit(db, "candidate_created", "admin", f"candidate={cid};poll={poll_id}")
                self._json(201, {"candidate_id": cid, "poll_id": poll_id}); return
            if parsed.path == "/api/vote":
                voter = self._voter()
                if not voter:
                    self._json(401, {"error": "Login required"}); return
                poll_id, candidate_id = int(body.get("poll_id", 1)), str(body.get("candidate_id", ""))
                db.execute("BEGIN IMMEDIATE")
                now = int(time.time())
                poll = db.execute("SELECT opens_at,closes_at FROM polls WHERE id=?", (poll_id,)).fetchone()
                person = db.execute("SELECT age,region FROM voters WHERE voter_id=?", (voter,)).fetchone()
                candidate = db.execute("SELECT region FROM candidates WHERE id=? AND poll_id=?", (candidate_id, poll_id)).fetchone()
                if not poll:
                    db.rollback(); self._json(404, {"error": "Poll not found"}); return
                if now < poll["opens_at"] or now > poll["closes_at"]:
                    db.rollback(); audit(db, "vote_rejected", voter, "poll_closed_or_not_open"); self._json(409, {"error": "Poll is not open"}); return
                if not person or person["age"] < 18:
                    db.rollback(); self._json(403, {"error": "Voter is not eligible"}); return
                if not candidate:
                    db.rollback(); self._json(404, {"error": "Candidate does not belong to this poll"}); return
                if region_key(person["region"]) != region_key(candidate["region"]):
                    db.rollback(); audit(db, "vote_rejected", voter, "region_mismatch"); self._json(403, {"error": "Candidate is outside your assigned region"}); return
                receipt = secrets.token_urlsafe(18)
                db.execute("INSERT INTO participation(poll_id,voter_id,cast_at) VALUES(?,?,?)", (poll_id, voter, now))
                db.execute("INSERT INTO ballots(receipt,poll_id,candidate_id,cast_at) VALUES(?,?,?,?)", (receipt, poll_id, candidate_id, now))
                audit(db, "vote_cast", voter, f"receipt={receipt}")
                db.commit()
                self._json(201, {"accepted": True, "receipt": receipt, "message": "Ballot recorded; candidate choice is not returned"}); return
            if parsed.path == "/api/logout":
                auth = self.headers.get("Authorization", "")
                if auth.startswith("Bearer "):
                    with self.server.session_lock:
                        self.server.sessions.pop(auth[7:], None)
                self._json(200, {"logged_out": True}); return
            self._json(404, {"error": "Unknown API endpoint"})
        finally:
            db.close()


def make_server(host="127.0.0.1", port=8080, db_path=None):
    initialize(db_path)
    return DemoServer((host, port), Handler, db_path)


def main():
    host = os.environ.get("VOTING_HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", os.environ.get("VOTING_PORT", "8080")))
    server = make_server(host, port)
    print(f"Demo web app listening on http://{host}:{port} (database: {server.db_path})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
