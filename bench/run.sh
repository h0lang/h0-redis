#!/usr/bin/env bash
set -euo pipefail
BIN="${1:-./h0-redis}"
REAL_REDIS="${2:-redis-server}"

LC_ALL=C python3 - "$BIN" "$REAL_REDIS" <<'PY'
import concurrent.futures, os, shutil, socket, subprocess, sys, time

H0, REAL = sys.argv[1], sys.argv[2]

def resp(*parts):
    return (f"*{len(parts)}\r\n" + "".join(f"${len(p.encode())}\r\n{p}\r\n" for p in parts)).encode()

def vmrss_kb(pid):
    p = f"/proc/{pid}/status"
    if not os.path.exists(p): return 0
    for ln in open(p):
        if ln.startswith("VmRSS:"): return int(ln.split()[1])
    return 0

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def bench_one(label, cmd, port, is_h0=False):
    print(f"\n=== {label} ({os.path.getsize(cmd[0]):,} B / {os.path.getsize(cmd[0])/1024:.1f} KB) ===")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        if is_h0:
            bound = int(proc.stdout.readline().decode().strip())
            assert bound == port
        else:
            for _ in range(100):
                try:
                    s0 = socket.create_connection(("127.0.0.1", port), timeout=0.2)
                    s0.close(); break
                except OSError:
                    time.sleep(0.05)
        time.sleep(0.05)
        idle_rss = vmrss_kb(proc.pid)
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        for name, payload, expect in [
            ("PING (seq)", resp("PING"), b"+PONG\r\n"),
            ("SET  (seq)", resp("SET", "bench_key", "bench_value_0123456789"), b"+OK\r\n"),
            ("GET  (seq)", resp("GET", "bench_key"), b"$22\r\nbench_value_0123456789\r\n"),
            ("INCR (seq)", resp("INCR", "bench_ctr"), None),
        ]:
            N = 5000; lats = []
            t_start = time.perf_counter()
            for i in range(1, N + 1):
                t0 = time.perf_counter()
                s.sendall(payload)
                r = s.recv(256)
                lats.append((time.perf_counter() - t0) * 1e6)
                if expect is not None: assert r == expect
                else: assert r == f":{i}\r\n".encode()
            dt = time.perf_counter() - t_start; lats.sort()
            print(f"  {name:14s} | {N/dt:9,.0f} req/s | p50={lats[int(N*0.5)]:5.1f} us | p99={lats[int(N*0.99)]:6.1f} us")

        P = 16
        for name, unit, ulen in [("PING (P=16)", resp("PING"), 7), ("GET  (P=16)", resp("GET", "bench_key"), 29)]:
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
            print(f"  {name:14s} | {(batches*P)/dt:9,.0f} req/s")

        val64 = "v" * 64
        for base in range(0, 10000, 50):
            s.sendall(b"".join(resp("SET", f"key:{k:05d}", val64) for k in range(base, base + 50)))
            got = 0
            while got < 250:
                d = s.recv(250 - got)
                if not d: raise RuntimeError("eof")
                got += len(d)
        rss_10k = vmrss_kb(proc.pid)
        s.close()

        def worker(cid):
            cs = socket.create_connection(("127.0.0.1", port), timeout=5)
            cs.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            req = resp("GET", f"key:{cid*100:05d}")
            for _ in range(500):
                cs.sendall(req)
                assert len(cs.recv(256)) == 71
            cs.close()
        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            for f in [ex.submit(worker, c) for c in range(16)]: f.result()
        dt = time.perf_counter() - t0
        print(f"  {'16 clients':14s} | {8000/dt:9,.0f} req/s | idle VmRSS={idle_rss:,} KB | 10k-keys VmRSS={rss_10k:,} KB")
    finally:
        proc.terminate()
        try: proc.wait(timeout=2)
        except Exception: proc.kill()

p1 = free_port()
bench_one("h0-redis", [H0, str(p1)], p1, is_h0=True)
real_path = shutil.which(REAL) if not os.path.isfile(REAL) else REAL
if real_path:
    p2 = free_port()
    bench_one("redis-server", [real_path, "--bind", "127.0.0.1", "--port", str(p2), "--save", "", "--appendonly", "no", "--dir", "/tmp", "--loglevel", "warning"], p2, is_h0=False)
PY
