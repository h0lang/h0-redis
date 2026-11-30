#!/usr/bin/env bash
set -euo pipefail
BIN="${1:-./h0-redis}"

python3 - "$BIN" <<'PY'
import os, socket, subprocess, sys, time

H0 = sys.argv[1]
print(f"h0-redis binary: {os.path.getsize(H0):,} B ({os.path.getsize(H0)/1024:.1f} KB)")
proc = subprocess.Popen([H0], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
try:
    port = int(proc.stdout.readline().decode().strip())
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    def resp(*parts):
        return (f"*{len(parts)}\r\n" + "".join(f"${len(p.encode())}\r\n{p}\r\n" for p in parts)).encode()

    for label, payload, expect in [
        ("PING (seq)", resp("PING"), b"+PONG\r\n"),
        ("SET  (seq)", resp("SET", "bench_key", "bench_value_0123456789"), b"+OK\r\n"),
        ("GET  (seq)", resp("GET", "bench_key"), b"$22\r\nbench_value_0123456789\r\n"),
    ]:
        N = 5000
        lats = []
        t_start = time.perf_counter()
        for _ in range(N):
            t0 = time.perf_counter()
            s.sendall(payload)
            r = s.recv(256)
            lats.append((time.perf_counter() - t0) * 1e6)
            assert r == expect
        dt = time.perf_counter() - t_start
        lats.sort()
        print(f"  {label:12s} | {N/dt:9,.0f} req/s | p50={lats[int(N*0.5)]:5.1f} us | p99={lats[int(N*0.99)]:6.1f} us")

    P = 16
    for label, unit, ulen in [("PING (P=16)", resp("PING"), 7), ("GET  (P=16)", resp("GET", "bench_key"), 29)]:
        batch = unit * P; exp = ulen * P; batches = 1250
        t0 = time.perf_counter()
        for _ in range(batches):
            s.sendall(batch)
            got = 0
            while got < exp:
                d = s.recv(exp - got)
                if not d: raise RuntimeError("eof")
                got += len(d)
        dt = time.perf_counter() - t0
        print(f"  {label:12s} | {(batches*P)/dt:9,.0f} req/s")

    if os.path.exists(f"/proc/{proc.pid}/status"):
        for ln in open(f"/proc/{proc.pid}/status"):
            if ln.startswith("VmRSS:"):
                print(f"Live VmRSS: {ln.split()[1]} KB")
    s.close()
finally:
    proc.terminate()
    try: proc.wait(timeout=2)
    except Exception: proc.kill()
PY
