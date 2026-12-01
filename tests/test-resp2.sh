#!/usr/bin/env bash
set -euo pipefail
BIN="${1:-./h0-redis}"

python3 - "$BIN" <<'PY'
import socket, subprocess, sys

BIN = sys.argv[1]

def resp(*parts):
    return (f"*{len(parts)}\r\n" + "".join(f"${len(p.encode())}\r\n{p}\r\n" for p in parts)).encode()

def run_suite(args, expected_port=None):
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        port = int(proc.stdout.readline().decode().strip())
        if expected_port is not None:
            assert port == expected_port, f"expected port {expected_port}, got {port}"
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        def cmd(*parts):
            s.sendall(resp(*parts))
            return s.recv(4096)
        assert cmd("PING") == b"+PONG\r\n"
        assert cmd("PING", "hello") == b"$5\r\nhello\r\n"
        assert cmd("SET", "k1", "v1") == b"+OK\r\n"
        assert cmd("SET", "k1", "v2", "NX") == b"$-1\r\n"
        assert cmd("SET", "k1", "v2", "XX", "GET") == b"$2\r\nv1\r\n"
        assert cmd("GET", "k1") == b"$2\r\nv2\r\n"
        assert cmd("INCR", "ctr") == b":1\r\n"
        assert cmd("INCR", "ctr") == b":2\r\n"
        assert cmd("EXPIRE", "k1", "60") == b":1\r\n"
        ttl = int(cmd("TTL", "k1").decode().strip()[1:])
        assert 1 <= ttl <= 60, f"unexpected TTL {ttl}"
        assert cmd("GET", "missing") == b"$-1\r\n"
        assert cmd("DEL", "k1", "ctr") == b":2\r\n"
        assert cmd("GET", "k1") == b"$-1\r\n"
        s.close()
        return port
    finally:
        proc.terminate()
        try: proc.wait(timeout=2)
        except Exception: proc.kill()

p1 = run_suite([BIN])
s0 = socket.socket(); s0.bind(("127.0.0.1", 0)); free_p = s0.getsockname()[1]; s0.close()
p2 = run_suite([BIN, str(free_p)], expected_port=free_p)
assert subprocess.run([BIN, "99999"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0
assert subprocess.run([BIN, "notaport"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0
print(f"ALL RESP2 + CLI PORT TESTS PASSED (ephemeral={p1}, explicit={p2})!")
PY
