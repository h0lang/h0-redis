# h0-redis

**A 37.6 KB zero-dependency Redis RESP2 in-memory KV server written in pure [H0](https://github.com/h0lang/h0) — 399,264 GET req/s, 25.4 µs p50 latency, and 88 KB live RAM.**

[![h0-redis CI](https://github.com/h0lang/h0-redis/actions/workflows/ci.yml/badge.svg)](https://github.com/h0lang/h0-redis/actions/workflows/ci.yml)
[![Built with H0](https://img.shields.io/badge/built%20with-H0%20Tape-ff4e7f)](https://h0lang.com)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

`h0-redis` compiles 5 pure-H0 modules (`src/h0-redis.h0` + `std/resp2.h0`, `std/redis-store.h0`, `std/redis-commands.h0`, `std/redis-loop.h0`) with its own native TCP event loop into a single **37.6 KB static Linux ELF64** or **46.0 KB Windows PE** executable — using **88 KB (`0.09 MB`) of live RAM** while serving nearly **400,000 req/s** over real loopback TCP.

---

## Measured Live TCP Benchmarks (Debian Linux x86-64 · Loopback TCP)

| Workload | Throughput | p50 Latency | p99 Latency |
| --- | ---: | ---: | ---: |
| **`GET` (pipelined P=16, 20k reqs)** | **399,264 req/s** | — | — |
| **`PING` (pipelined P=16, 20k reqs)** | **327,539 req/s** | — | — |
| **`GET` (sequential 1-by-1, 5k reqs)** | **24,830 req/s** | **25.4 µs** | **78.9 µs** |
| **`SET` (sequential 1-by-1, 5k reqs)** | **21,922 req/s** | **52.0 µs** | **83.8 µs** |
| **`PING` (sequential 1-by-1, 5k reqs)** | **21,382 req/s** | **52.6 µs** | **86.8 µs** |

### Footprint Comparison

| Metric | **h0-redis** (Pure H0) | Typical `redis-server` (C) |
| --- | ---: | ---: |
| **Static binary size** | **37.6 KB** *(38,459 B)* | ~10–15 MB *(~350× larger)* |
| **Live memory (`VmRSS` under load)** | **88 KB** *(0.09 MB)* | ~10–15 MB *(>110× more RAM)* |
| **External dependencies** | **0** | libc / jemalloc / libssl |

> Reproduce with one command: `bash bench/run.sh ./h0-redis`

---

## Build & Run

```sh
git clone https://github.com/h0lang/h0.git
git clone https://github.com/h0lang/h0-redis.git
cd h0-redis
../h0/h0 build src/h0-redis.h0 -o h0-redis   # 37.6 KB static ELF64
./h0-redis                                   # prints bound loopback port on stdout
```

## License

Apache 2.0 — part of the [Project H0](https://h0lang.com) native ecosystem.
