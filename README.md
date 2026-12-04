# h0-redis

**A ~182 KB zero-dependency native Redis server written in pure [H0](https://github.com/h0lang/h0) — full Strings, Hashes, Lists, Sets, Sorted Sets (ZSets), Transactions (`MULTI`/`EXEC`), Pub/Sub, 16-DB `SELECT`, Glob `KEYS`/`SCAN`, and AOF Persistence in a single static binary.**

[![h0-redis CI](https://github.com/h0lang/h0-redis/actions/workflows/ci.yml/badge.svg)](https://github.com/h0lang/h0-redis/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/h0lang/h0-redis?label=release)](https://github.com/h0lang/h0-redis/releases/latest)
[![Built with H0](https://img.shields.io/badge/built%20with-H0%20Tape-ff4e7f)](https://h0lang.com)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

`h0-redis` compiles 5 pure-H0 modules (`src/h0-redis.h0`, `src/redis-resp.h0`, `src/redis-store.h0`, `src/redis-types.h0`, `src/redis-cmd.h0`) with its own non-blocking TCP event loop (`poll` on Linux, `WSAPoll` on Windows, up to 256 concurrent peers, 60 s Slowloris idle timeout) and a **demand-paged 12-class slab arena allocator** into a single **~182 KB static Linux ELF64 (PIE)** or **~196 KB Windows PE64** executable — with **zero external dependencies** (no libc, no pthread, no jemalloc).

> Prebuilt Linux x64 and Windows x64 binaries are attached to [GitHub Releases](https://github.com/h0lang/h0-redis/releases/latest).

---

## Supported Commands (80+ Commands)

- **Strings**: `SET` (`NX` | `XX` | `GET` | `KEEPTTL` | `EX` | `PX` | `EXAT` | `PXAT`), `GET`, `GETDEL`, `GETSET`, `MGET`, `MSET`, `MSETNX`, `SETNX`, `SETEX`, `PSETEX`, `APPEND`, `STRLEN`, `GETRANGE` (`SUBSTR`), `SETRANGE`, `INCR`, `DECR`, `INCRBY`, `DECRBY`, `INCRBYFLOAT`
- **Hashes**: `HSET`, `HMSET`, `HSETNX`, `HGET`, `HMGET`, `HDEL`, `HEXISTS`, `HLEN`, `HKEYS`, `HVALS`, `HGETALL`, `HINCRBY`, `HINCRBYFLOAT`
- **Lists**: `LPUSH`, `RPUSH`, `LPOP [count]`, `RPOP [count]`, `LLEN`, `LRANGE`, `LINDEX`, `LSET`, `LTRIM`, `LREM`
- **Sets**: `SADD`, `SREM`, `SMEMBERS`, `SISMEMBER`, `SMISMEMBER`, `SCARD`, `SPOP [count]`, `SUNION`, `SINTER`, `SDIFF`
- **Sorted Sets (ZSets)**: `ZADD` (`NX` | `XX` | `GT` | `LT` | `CH`), `ZREM`, `ZSCORE`, `ZCARD`, `ZRANK`, `ZREVRANK`, `ZRANGE` (`WITHSCORES` | `REV`), `ZREVRANGE`, `ZRANGEBYSCORE` (`-inf`/`+inf`, exclusive `(`, `WITHSCORES`), `ZCOUNT`, `ZINCRBY`, `ZPOPMIN`, `ZPOPMAX`
- **Keys & Expiry**: `DEL`, `UNLINK`, `EXISTS`, `TYPE`, `KEYS` (full glob `*`, `?`, `[abc]`, `[^a]`, `[a-z]`, `\x`), `SCAN` (`MATCH`, `COUNT`), `RENAME`, `RENAMENX`, `EXPIRE`, `PEXPIRE`, `EXPIREAT`, `PEXPIREAT`, `TTL`, `PTTL`, `PERSIST`
- **Transactions**: `MULTI`, `EXEC`, `DISCARD`
- **Pub/Sub**: `SUBSCRIBE`, `UNSUBSCRIBE`, `PUBLISH`
- **Server & Multi-DB**: `PING`, `ECHO`, `QUIT`, `SELECT` (`0..15`), `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `TIME`, `INFO`, `CLIENT ID`, `COMMAND`, `CONFIG`, inline text commands (`PING\r\n`)
- **AOF Persistence**: `--appendonly <path>` / `-a <path>` logs mutating RESP2 frames to disk and replays them automatically on startup.

## Architecture & Security Hardening

- **Demand-Paged Slab Arena Allocator**: 64 MiB virtual arena with 12 power-of-2 size-class freelists (`32 B .. 65,536 B`), eliminating per-key OS `mmap()` page overhead and cutting 10,000-key `VmRSS` by >10×.
- **Per-Process Keyed Hash Seed**: Randomized 64-bit FNV-1a + Murmur3 finalizer per server boot to prevent hash-flooding DoS.
- **Strict Resource Caps**: 256 max concurrent peers, 60 s idle peer timeout (Slowloris defense), 2 MiB max input frame cap, 64 MiB memory ceiling, 262,144 max keys per DB.
- **Zero-Dependency Native Binaries**: Static PIE ELF64 on Linux, High-Entropy ASLR PE64 on Windows.

## Build & Run

```sh
git clone https://github.com/h0lang/h0.git
git clone https://github.com/h0lang/h0-redis.git
cd h0-redis

# Linux x64 (~182 KB static PIE ELF64)
../h0/h0 build "$PWD/src/h0-redis.h0" \
  --with "$PWD/src/redis-resp.h0" \
  --with "$PWD/src/redis-store.h0" \
  --with "$PWD/src/redis-types.h0" \
  --with "$PWD/src/redis-cmd.h0" \
  -o h0-redis

# Run on an explicit port, ephemeral port, or with AOF persistence
./h0-redis 6379
./h0-redis 6379 --appendonly appendonly.aof
./h0-redis          # binds 127.0.0.1:0 and prints the bound port on stdout

# Run full 139-test live TCP suite
python3 -B tests/test-redis-full.py ./h0-redis
```

## Recorded redis-py client replay (Windows x64)

An owner-run fixture connects the released native H0 Redis **0.2.0** to **redis-py 8.2.0**, explicitly using **RESP2**. On Windows x64 with Python **3.12.14**, it checked ten exact Python `bool`, `bytes`, `int` and `None` results, including Hash operations and `SELECT` database isolation, on one held TCP connection. Two default `CLIENT SETINFO` metadata exchanges were observed separately; their acknowledgements do not establish metadata persistence.

The [source replay ZIP](https://github.com/h0lang/h0-redis/releases/download/v0.2.0/h0-redis-py-8.2.0-windows-replay-portable-2026-12-05.zip) includes the native executable, the separate hash-pinned Python client wheel, licenses, raw socket records, an offline verifier and its README recipe. It requires Python **>=3.11.3** with `venv`/`ensurepip` and a writable Windows folder. A fresh extraction, offline installation and the ten checks passed; the same captured result also passed normal and `-O` verification, including rejection of a deliberately wrong GET reference. The first trial's strict post-exit port-observation failure remains preserved.

ZIP SHA256: `3fb7596ea2e4b910856626145da3b17dbbc0ff6989d69980f5e2bb9d302a2549` (895,941 bytes).

[Verification JSON](https://github.com/h0lang/h0-redis/releases/download/v0.2.0/h0-redis-py-8.2.0-windows-verification-2026-12-05.json) SHA256: `5431ab3951ce7ce3d5f55642eca3489f9f6ab942948820818cfe3ea4be3cc439`.

This is a selected Windows-only client fixture, not a default RESP3 or full Redis compatibility test, performance benchmark, model run, upstream endorsement or external adoption.

## License

Apache 2.0 — part of the [Project H0](https://h0lang.com) native ecosystem.
