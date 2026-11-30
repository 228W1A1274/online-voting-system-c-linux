#!/usr/bin/env python3
"""Exercise the compiled C client against the C TCP server."""
import os
import socket
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    port = free_port()
    now = int(time.time())
    with tempfile.TemporaryDirectory(prefix="voting-client-") as temp:
        env = os.environ.copy()
        env["VOTING_DATA_DIR"] = str(Path(temp) / "data")
        server = subprocess.Popen(
            [str(ROOT / "server"), str(port), str(now - 5), str(now + 120)],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("server exited before client test")
                try:
                    probe = socket.create_connection(("127.0.0.1", port), timeout=0.2)
                    probe.close()
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("server did not start")

            commands = (
                "REGISTER CLIENTTEST 25 North Client_Test DEMO-CLIENTTEST\n"
                "CANDIDATES\n"
                "MYVOTE\n"
                "QUIT\n"
            )
            result = subprocess.run(
                [str(ROOT / "client"), "127.0.0.1", str(port)],
                input=commands.encode("ascii"), stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, cwd=str(ROOT), env=env, timeout=10
            )
            output = result.stdout.decode("utf-8", "replace")
            errors = result.stderr.decode("utf-8", "replace")
            if result.returncode != 0:
                raise RuntimeError("C client failed: " + errors + "\n" + output)
            if "OK Registered and authenticated" not in output:
                raise RuntimeError("C client registration failed:\n" + output + "\n" + errors)
            if "RESULT TOTAL_CANDIDATES=6" not in output:
                raise RuntimeError("C client candidate listing failed:\n" + output)
            if "RESULT participation=NOT_RECORDED" not in output:
                raise RuntimeError("C client MYVOTE failed:\n" + output)
            print("PASS: C client registers, lists candidates and checks participation")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
