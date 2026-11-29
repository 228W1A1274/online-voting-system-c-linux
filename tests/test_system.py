import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HOST = "127.0.0.1"
PORT = 18080


def start_server():
    process = subprocess.Popen(
        ["./server", str(PORT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.5)
    return process


def request(command):
    with socket.create_connection((HOST, PORT), timeout=3) as sock:
        sock.sendall((command + "\n").encode())
        chunks = []
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
            if len(chunk) < 4096:
                break
        return b"".join(chunks).decode().strip()


def test_eligibility_and_region():
    assert request("AUTH V001 21 North").startswith("OK")
    assert request("AUTH V003 17 North").startswith("ERROR")
    assert request("AUTH V999 25 Unknown").startswith("ERROR")


def test_duplicate_vote():
    assert request("AUTH V002 19 South").startswith("OK")
    first = request("VOTE C003")
    second = request("VOTE C004")
    assert first.startswith("OK"), first
    assert second.startswith("ERROR"), second


def test_concurrent_votes():
    def vote(index):
        voter = f"VX{index:04d}"
        auth = request(f"AUTH {voter} 20 North")
        if not auth.startswith("OK"):
            return auth
        return request("VOTE C001")

    with ThreadPoolExecutor(max_workers=40) as pool:
        responses = list(pool.map(vote, range(100)))

    successful = sum(response.startswith("OK") for response in responses)
    assert successful == 100, successful


def test_network_and_dashboard():
    candidates = request("CANDIDATES")
    assert candidates.startswith("RESULT")
    dashboard = request("DASHBOARD")
    assert "TOTAL_POLLS" in dashboard
    assert "TOTAL_VOTES_CAST" in dashboard
    assert "WINNER" in dashboard


def test_database_consistency():
    stats = request("STATS")
    assert stats.startswith("RESULT")
    fields = dict(part.split("=") for part in stats.replace("RESULT ", "").split("|"))
    assert int(fields["TOTAL_VOTES_CAST"]) >= 102


def test_response_time():
    start = time.monotonic()
    assert request("STATUS").startswith("RESULT")
    elapsed = time.monotonic() - start
    assert elapsed < 1.0, elapsed


def main():
    process = start_server()
    try:
        tests = [
            test_eligibility_and_region,
            test_duplicate_vote,
            test_concurrent_votes,
            test_network_and_dashboard,
            test_database_consistency,
            test_response_time,
        ]
        for test in tests:
            test()
            print("PASS", test.__name__)
        print("All tests passed")
    finally:
        process.terminate()
        process.wait(timeout=3)


if __name__ == "__main__":
    main()
