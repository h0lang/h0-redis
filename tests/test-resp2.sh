#!/usr/bin/env bash
set -euo pipefail
BIN="${1:-./h0-redis}"

python3 - "$BIN" <<'PY'
import socket, subprocess, sys

proc = subprocess.Popen([sys.argv[1]], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
try:
    port = int(proc.stdout.readline().decode().strip())
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    def resp(*parts):
        return (f"*{len(parts)}\r\n" + "".join(f"${len(p.encode())}\r\n{p}\r\n" for p in parts)).encode()
    def cmd(*parts):
        s.sendall(resp(*parts))
        return s.recv(4096)
    assert cmd("PING") == b"+PONG\r\n"
    assert cmd("SET", "k1", "v1") == b"+OK\r\n"
    assert cmd("GET", "k1") == b"$2\r\nv1\r\n"
    assert cmd("GET", "missing") == b"$-1\r\n"
    assert cmd("DEL", "k1") == b":1\r\n"
    assert cmd("GET", "k1") == b"$-1\r\n"
    s.close()
    print(f"ALL 6 RESP2 PROTOCOL TESTS PASSED ON PORT {port}!")
finally:
    proc.terminate()
    try: proc.wait(timeout=2)
    except Exception: proc.kill()
PY
