# h0-redis

**A 41.3 KB zero-dependency Redis RESP2 in-memory KV server written in pure [H0](https://github.com/h0lang/h0) — 71× smaller than `redis-server 7.4.2`, matching Redis on sequential/pipelined `GET`/`PING`/`INCR` with 4–88 KB idle RAM.**

[![h0-redis CI](https://github.com/h0lang/h0-redis/actions/workflows/ci.yml/badge.svg)](https://github.com/h0lang/h0-redis/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/h0lang/h0-redis?label=release)](https://github.com/h0lang/h0-redis/releases/latest)
[![Built with H0](https://img.shields.io/badge/built%20with-H0%20Tape-ff4e7f)](https://h0lang.com)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

`h0-redis` compiles 5 pure-H0 modules (`src/h0-redis.h0` + `std/resp2.h0`, `std/redis-store.h0`, `std/redis-commands.h0`, `std/redis-loop.h0`) with its own non-blocking TCP event loop (`epoll`/poll on Linux, `WSAPoll` on Windows, up to 256 concurrent peers) into a single **41.3 KB static Linux ELF64** or **55.5 KB Windows PE** executable — with **zero external dependencies**.

> Prebuilt Linux x64 and Windows x64 binaries are attached to [GitHub Releases](https://github.com/h0lang/h0-redis/releases/latest).

---

## Head-to-Head vs Real `redis-server 7.4.2` (Same Debian Linux x86-64 Host, Loopback TCP)

Both servers ran back-to-back on the exact same machine with `TCP_NODELAY` (`redis-server 7.4.2` compiled with `-O3 -flto MALLOC=libc`, `--save "" --appendonly no`). Live process RAM is read directly from `/proc/<pid>/status` (`VmRSS`).

| Workload (Loopback TCP) | **h0-redis** (`41.3 KB` ELF) | **`redis-server 7.4.2`** (`2,929 KB`) | Comparison |
| --- | ---: | ---: | ---: |
| **Static binary size** | **41.3 KB** *(0 deps)* | 2,929 KB *(+libc/pthread)* | **71× smaller** |
| **`PING` sequential (5k reqs)** | **15,092 req/s** *(p50 21.8 µs, p99 44.9 µs)* | 9,753 req/s *(p50 25.5 µs, p99 58.1 µs)* | **1.55× faster** |
| **`GET` sequential (5k reqs)** | **14,913 req/s** *(p50 21.5 µs, p99 46.2 µs)* | 12,534 req/s *(p50 20.3 µs, p99 49.9 µs)* | **1.19× faster** |
| **`SET` sequential (5k reqs)** | **12,771 req/s** *(p50 21.1 µs, p99 43.2 µs)* | 14,852 req/s *(p50 20.0 µs, p99 37.7 µs)* | 0.86× |
| **`INCR` sequential (5k reqs)** | **12,529 req/s** *(p50 22.3 µs, p99 43.8 µs)* | 12,526 req/s *(p50 20.0 µs, p99 47.1 µs)* | **1.00× (parity)** |
| **`PING` pipelined (P=16, 20k)** | **144,193 req/s** | 140,344 req/s | **1.03× (parity)** |
| **`GET` pipelined (P=16, 20k)** | **223,791 req/s** | 229,593 req/s | **0.97× (parity)** |
| **Idle / warm single-key `VmRSS`** | **4–88 KB** *(0.004–0.09 MB)* | 5,484 KB *(5.36 MB)* | **62×–1,370× smaller** |
| **10,000 keys (64 B val) `VmRSS`** | **39.0 MB** *(1 `mmap` page / key)* | **7.79 MB** *(slab allocator)* | See architecture note |
| **10,000 keys random `GET`** | **3,286 req/s** *(p50 88.3 µs)* | 9,100 req/s *(p50 28.2 µs)* | See architecture note |
| **16 concurrent clients (16k GETs @10k keys)** | **5,387 req/s** *(2,970 ms)* | 12,467 req/s *(1,283 ms)* | See architecture note |

> **Honest Architecture & Scope Note**: `h0-redis` is a minimal embedded/ephemeral KV subset — not a full Redis replacement (no persistence, pub/sub, Lua, streams, or cluster). On low-key caches and local agent coordination, its 41.3 KB binary matches or beats `redis-server 7.4.2` in latency and throughput at ~4–88 KB RAM. At 10,000+ keys, `std/redis-store.h0` currently uses a fixed 256-bucket FNV-1a chained hash table (~39 entries/bucket) and calls raw OS `mmap()` per entry (`:m0`, 4 KB page minimum per key), which causes `VmRSS` to reach 39 MB and chain traversal to slow random `GET` vs Redis's slab allocator and dynamic rehashing.
>
> Reproduce with one command: `bash bench/run.sh ./h0-redis`

---

## Supported RESP2 Commands

- `PING [message]` — returns `+PONG` or echoes bulk string
- `SET key value [NX | XX] [GET] [KEEPTTL | EX sec | PX ms | EXAT ts | PXAT ms-ts]`
- `GET key` — bulk string or null bulk (`$-1\r\n`)
- `DEL key [key ...]` — deletes one or more keys, returns integer count
- `INCR key` — signed 64-bit atomic integer increment (creates key at `1` if absent)
- `EXPIRE key seconds [NX | XX | GT | LT]` & `PEXPIRE key ms [NX | XX | GT | LT]`
- `TTL key` & `PTTL key` — remaining lifetime (`-2` missing, `-1` no expiry); active 25 ms sweep + lazy expiration on read
- Up to 256 simultaneous TCP connections, 16 MiB input buffer cap, 256 KiB output backpressure

## Start a local RESP2 server

Install from the [Debian or Ubuntu x64 package](https://github.com/h0lang/h0/releases/tag/v0.1.1) or the [Windows Scoop bucket](https://github.com/h0lang/scoop-h0). Start the server on port 16379:

```sh
h0-redis 16379
```

The server listens on loopback and prints `16379`. From a second terminal, if you have `redis-cli`, run:

```sh
redis-cli -h 127.0.0.1 -p 16379 ping
```

The reply is `PONG`. Stop the server with Ctrl+C when finished.

## Build & Run

```sh
git clone https://github.com/h0lang/h0.git
git clone https://github.com/h0lang/h0-redis.git
cd h0-redis

# Linux x64 (41.3 KB static ELF64)
../h0/h0 build src/h0-redis.h0 -o h0-redis

# Run on an explicit port (e.g. 6379) or omit for an OS-assigned ephemeral port
./h0-redis 6379    # prints "6379" on stdout when ready
./h0-redis         # binds 127.0.0.1:0 and prints the bound port on stdout
```

## License

Apache 2.0 — part of the [Project H0](https://h0lang.com) native ecosystem.
