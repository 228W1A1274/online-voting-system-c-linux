#!/usr/bin/env python3
"""Automated functional, concurrency, persistence, recovery, and latency checks."""
import concurrent.futures
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import web_demo


class VotingDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmp.name, "demo.sqlite3")
        cls.server = web_demo.make_server("127.0.0.1", 0, cls.db_path)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(timeout=3)
        cls.tmp.cleanup()

    def request(self, path, data=None, token=None, admin=None, timeout=10):
        headers = {}
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = "Bearer " + token
        if admin:
            headers["X-Admin-Token"] = admin
        req = urllib.request.Request(self.base + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                payload = response.read()
                return response.status, json.loads(payload) if "json" in response.headers.get("Content-Type", "") else payload
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def register_login(self, voter_id, region="North", age=30):
        status, _ = self.request("/api/register", {"voter_id": voter_id, "age": age, "region": region, "password": "demo-pass-123"})
        self.assertEqual(status, 201)
        status, result = self.request("/api/login", {"voter_id": voter_id, "password": "demo-pass-123"})
        self.assertEqual(status, 200)
        return result["token"]

    def test_browser_and_candidate_connectivity(self):
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"Online Voting System", body)
        status, result = self.request("/api/candidates?poll_id=1")
        self.assertEqual(status, 200)
        self.assertEqual(len(result["candidates"]), 6)

    def test_registration_login_age_and_authentication(self):
        status, result = self.request("/api/register", {"voter_id": "minor-a", "age": 17, "region": "North", "password": "demo-pass-123"})
        self.assertEqual(status, 201); self.assertFalse(result["eligible_by_age"])
        status, _ = self.request("/api/login", {"voter_id": "minor-a", "password": "demo-pass-123"})
        self.assertEqual(status, 401)
        status, _ = self.request("/api/vote", {"poll_id": 1, "candidate_id": "C001"})
        self.assertEqual(status, 401)
        status, _ = self.request("/api/login", {"voter_id": "minor-a", "password": "wrong-pass"})
        self.assertEqual(status, 401)

    def test_region_case_insensitive_and_candidate_id_validation(self):
        token = self.register_login("west-a", "WEST")
        status, result = self.request("/api/vote", {"poll_id": 1, "candidate_id": "C006"}, token)
        self.assertEqual(status, 201)
        token2 = self.register_login("south-a", "South")
        status, _ = self.request("/api/vote", {"poll_id": 1, "candidate_id": "C006"}, token2)
        self.assertEqual(status, 403)
        status, _ = self.request("/api/vote", {"poll_id": 1, "candidate_id": "C007"}, token2)
        self.assertEqual(status, 404)

    def test_duplicate_vote_and_vote_counting(self):
        token = self.register_login("north-one")
        self.assertEqual(self.request("/api/vote", {"poll_id": 1, "candidate_id": "C001"}, token)[0], 201)
        self.assertEqual(self.request("/api/vote", {"poll_id": 1, "candidate_id": "C002"}, token)[0], 409)
        _, dashboard = self.request("/api/dashboard?poll_id=1")
        self.assertEqual(dashboard["total_votes_cast"], 2)  # includes the West test ballot
        counts = {c["id"]: c["votes"] for c in dashboard["candidates"]}
        self.assertEqual(counts["C001"], 1)

    def test_admin_poll_candidate_controls_and_window_validation(self):
        now = int(time.time())
        status, _ = self.request("/api/admin/polls", {"name": "Future", "opens_at": now + 3600, "closes_at": now + 7200}, admin=web_demo.ADMIN_TOKEN)
        self.assertEqual(status, 201)
        status, poll = self.request("/api/admin/polls", {"name": "Closed", "opens_at": now - 7200, "closes_at": now - 3600}, admin=web_demo.ADMIN_TOKEN)
        self.assertEqual(status, 201)
        closed_id = poll["poll_id"]
        token = self.register_login("future-voter")
        self.assertEqual(self.request("/api/vote", {"poll_id": 2, "candidate_id": "C001"}, token)[0], 409)
        status, _ = self.request("/api/admin/candidates", {"id": "X1", "name": "North candidate", "region": "North", "poll_id": closed_id}, admin=web_demo.ADMIN_TOKEN)
        self.assertEqual(status, 201)
        _, dash = self.request(f"/api/dashboard?poll_id={closed_id}")
        self.assertTrue(dash["results_available"])
        self.assertEqual(dash["total_candidates"], 1)
        self.assertEqual(self.request("/api/admin/polls", {"name": "No auth", "opens_at": now, "closes_at": now+10})[0], 403)

    def test_concurrent_votes_consistency_and_dashboard_metrics(self):
        voters = [(f"load-{i}", self.register_login(f"load-{i}")) for i in range(16)]
        def cast(item):
            voter, token = item
            return self.request("/api/vote", {"poll_id": 1, "candidate_id": "C001"}, token)[0]
        start = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            statuses = list(pool.map(cast, voters))
        elapsed = time.monotonic() - start
        self.assertEqual(statuses, [201] * 16)
        self.assertLess(elapsed, 20.0, "basic local concurrency test exceeded 20 seconds")
        _, dashboard = self.request("/api/dashboard?poll_id=1")
        self.assertGreaterEqual(dashboard["total_votes_cast"], 18)
        c1 = next(c for c in dashboard["candidates"] if c["id"] == "C001")
        self.assertEqual(c1["votes"], 17)  # one earlier North ballot + 16 concurrent ballots
        self.assertGreaterEqual(dashboard["peak_concurrent_requests"], 1)
        self.assertIn("region_voter_statistics", dashboard)
        self.assertIn("region_candidate_statistics", dashboard)

    def test_audit_and_database_consistency(self):
        db = web_demo.connect_db(self.db_path)
        try:
            self.assertGreater(db.execute("SELECT COUNT(*) FROM audit").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM participation").fetchone()[0],
                             db.execute("SELECT COUNT(*) FROM ballots").fetchone()[0])
        finally:
            db.close()

    def test_network_disconnect_does_not_corrupt_service(self):
        sock = __import__("socket").create_connection(("127.0.0.1", self.port), timeout=2)
        sock.close()
        status, result = self.request("/api/dashboard?poll_id=1")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(result["total_votes_cast"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
