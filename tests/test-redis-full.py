#!/usr/bin/env python3
"""Comprehensive live TCP RESP2 test suite for h0-redis (v0.2.0)."""
import os
import socket
import subprocess
import sys
import tempfile
import time

BIN = sys.argv[1] if len(sys.argv) > 1 else "./h0-redis"


def encode_resp(*parts):
    out = [f"*{len(parts)}\r\n".encode()]
    for p in parts:
        b = p.encode() if isinstance(p, str) else p
        out.append(f"${len(b)}\r\n".encode() + b + b"\r\n")
    return b"".join(out)


class RespClient:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.f = self.sock.makefile("rb")

    def close(self):
        try:
            self.f.close()
        finally:
            self.sock.close()

    def read_reply(self):
        line = self.f.readline()
        if not line:
            raise EOFError("connection closed")
        prefix = line[:1]
        body = line[1:-2]
        if prefix == b"+":
            return ("+", body.decode())
        if prefix == b"-":
            return ("-", body.decode())
        if prefix == b":":
            return int(body)
        if prefix == b"$":
            n = int(body)
            if n == -1:
                return None
            data = self.f.read(n)
            crlf = self.f.read(2)
            assert crlf == b"\r\n", f"bad bulk crlf: {crlf!r}"
            return data.decode()
        if prefix == b"*":
            n = int(body)
            if n == -1:
                return None
            return [self.read_reply() for _ in range(n)]
        raise AssertionError(f"unexpected RESP prefix: {line!r}")

    def cmd(self, *parts):
        self.sock.sendall(encode_resp(*parts))
        return self.read_reply()


def start_server(args):
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    line = proc.stdout.readline().decode().strip()
    assert line.isdigit(), f"expected port on stdout, got {line!r}"
    return proc, int(line)


def stop_server(proc):
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except Exception:
        proc.kill()
        proc.wait(timeout=3)


def run_all_tests():
    proc, port = start_server([BIN])
    passed = 0

    def check(name, cond, detail=""):
        nonlocal passed
        if not cond:
            raise AssertionError(f"FAIL [{name}]: {detail}")
        passed += 1

    try:
        c = RespClient(port)

        # 1. Connection, Inline, Server
        check("PING", c.cmd("PING") == ("+", "PONG"))
        check("PING arg", c.cmd("PING", "hello") == "hello")
        check("ECHO", c.cmd("ECHO", "h0lang") == "h0lang")
        c.sock.sendall(b"PING\r\n")
        check("Inline PING", c.read_reply() == ("+", "PONG"))
        t = c.cmd("TIME")
        check("TIME", isinstance(t, list) and len(t) == 2 and int(t[0]) > 1700000000)
        info = c.cmd("INFO")
        check("INFO", isinstance(info, str) and "redis_version:" in info and "used_memory:" in info)
        cid = c.cmd("CLIENT", "ID")
        check("CLIENT ID", isinstance(cid, int) and cid >= 1)

        # 2. Strings
        check("SET", c.cmd("SET", "k1", "v1") == ("+", "OK"))
        check("GET", c.cmd("GET", "k1") == "v1")
        check("SET NX fail", c.cmd("SET", "k1", "v2", "NX") is None)
        check("SET XX GET", c.cmd("SET", "k1", "v2", "XX", "GET") == "v1")
        check("GET after XX", c.cmd("GET", "k1") == "v2")
        check("SETNX existing", c.cmd("SETNX", "k1", "v3") == 0)
        check("SETNX new", c.cmd("SETNX", "k2", "v2") == 1)
        check("GETSET", c.cmd("GETSET", "k2", "v2b") == "v2")
        check("GETDEL", c.cmd("GETDEL", "k2") == "v2b")
        check("GET after GETDEL", c.cmd("GET", "k2") is None)
        check("MSET", c.cmd("MSET", "m1", "a", "m2", "b", "m3", "c") == ("+", "OK"))
        check("MGET", c.cmd("MGET", "m1", "missing", "m3") == ["a", None, "c"])
        check("MSETNX fail", c.cmd("MSETNX", "m1", "x", "m4", "d") == 0)
        check("MSETNX ok", c.cmd("MSETNX", "m4", "d", "m5", "e") == 1)
        check("APPEND new", c.cmd("APPEND", "app", "hello") == 5)
        check("APPEND existing", c.cmd("APPEND", "app", " world") == 11)
        check("STRLEN", c.cmd("STRLEN", "app") == 11)
        check("GETRANGE", c.cmd("GETRANGE", "app", "0", "4") == "hello")
        check("GETRANGE neg", c.cmd("GETRANGE", "app", "-5", "-1") == "world")
        check("SETRANGE", c.cmd("SETRANGE", "app", "6", "Redis") == 11)
        check("GET after SETRANGE", c.cmd("GET", "app") == "hello Redis")
        check("INCR", c.cmd("INCR", "ctr") == 1)
        check("INCRBY", c.cmd("INCRBY", "ctr", "10") == 11)
        check("DECR", c.cmd("DECR", "ctr") == 10)
        check("DECRBY", c.cmd("DECRBY", "ctr", "15") == -5)
        check("INCRBYFLOAT", c.cmd("INCRBYFLOAT", "flt", "10.5") == "10.5")
        check("INCRBYFLOAT 2", c.cmd("INCRBYFLOAT", "flt", "-0.25") == "10.25")
        check("SETEX", c.cmd("SETEX", "tmp1", "60", "val") == ("+", "OK"))
        ttl = c.cmd("TTL", "tmp1")
        check("TTL", 1 <= ttl <= 60, ttl)
        check("PERSIST", c.cmd("PERSIST", "tmp1") == 1)
        check("TTL after PERSIST", c.cmd("TTL", "tmp1") == -1)
        check("PSETEX short", c.cmd("PSETEX", "exp_short", "80", "bye") == ("+", "OK"))
        time.sleep(0.15)
        check("Expired key gone", c.cmd("GET", "exp_short") is None)

        # 3. Keys, Glob, SCAN, RENAME
        check("EXISTS", c.cmd("EXISTS", "k1", "m1", "nope") == 2)
        check("TYPE str", c.cmd("TYPE", "k1") == ("+", "string"))
        check("TYPE none", c.cmd("TYPE", "nope") == ("+", "none"))
        check("RENAME", c.cmd("RENAME", "m5", "m5_renamed") == ("+", "OK"))
        check("GET renamed", c.cmd("GET", "m5_renamed") == "e")
        check("RENAMENX fail", c.cmd("RENAMENX", "m5_renamed", "m4") == 0)
        keys = set(c.cmd("KEYS", "m?"))
        check("KEYS glob ?", keys == {"m1", "m2", "m3", "m4"}, keys)
        keys_cc = set(c.cmd("KEYS", "m[1-3]"))
        check("KEYS glob [1-3]", keys_cc == {"m1", "m2", "m3"}, keys_cc)
        cursor = "0"
        scanned = set()
        while True:
            res = c.cmd("SCAN", cursor, "MATCH", "m*", "COUNT", "2")
            cursor = res[0]
            scanned.update(res[1])
            if cursor == "0":
                break
        check("SCAN MATCH", {"m1", "m2", "m3", "m4", "m5_renamed"}.issubset(scanned), scanned)

        # 4. Hashes
        check("HSET", c.cmd("HSET", "h1", "f1", "v1", "f2", "10") == 2)
        check("TYPE hash", c.cmd("TYPE", "h1") == ("+", "hash"))
        check("HGET", c.cmd("HGET", "h1", "f1") == "v1")
        check("HSETNX fail", c.cmd("HSETNX", "h1", "f1", "x") == 0)
        check("HSETNX ok", c.cmd("HSETNX", "h1", "f3", "v3") == 1)
        check("HMGET", c.cmd("HMGET", "h1", "f1", "missing", "f3") == ["v1", None, "v3"])
        check("HEXISTS", c.cmd("HEXISTS", "h1", "f2") == 1)
        check("HLEN", c.cmd("HLEN", "h1") == 3)
        check("HKEYS", set(c.cmd("HKEYS", "h1")) == {"f1", "f2", "f3"})
        check("HVALS", set(c.cmd("HVALS", "h1")) == {"v1", "10", "v3"})
        ga = c.cmd("HGETALL", "h1")
        check("HGETALL", dict(zip(ga[0::2], ga[1::2])) == {"f1": "v1", "f2": "10", "f3": "v3"})
        check("HINCRBY", c.cmd("HINCRBY", "h1", "f2", "5") == 15)
        check("HINCRBYFLOAT", c.cmd("HINCRBYFLOAT", "h1", "f2", "0.5") == "15.5")
        check("HDEL", c.cmd("HDEL", "h1", "f1", "f2", "f3") == 3)
        check("Empty hash deleted", c.cmd("EXISTS", "h1") == 0)
        check("WRONGTYPE GET on hash", c.cmd("HSET", "h2", "a", "b") == 1 and c.cmd("GET", "h2")[0] == "-")

        # 5. Lists
        check("RPUSH", c.cmd("RPUSH", "l1", "a", "b", "c") == 3)
        check("LPUSH", c.cmd("LPUSH", "l1", "0") == 4)
        check("TYPE list", c.cmd("TYPE", "l1") == ("+", "list"))
        check("LLEN", c.cmd("LLEN", "l1") == 4)
        check("LRANGE", c.cmd("LRANGE", "l1", "0", "-1") == ["0", "a", "b", "c"])
        check("LINDEX", c.cmd("LINDEX", "l1", "-2") == "b")
        check("LSET", c.cmd("LSET", "l1", "1", "A") == ("+", "OK"))
        check("LPOP", c.cmd("LPOP", "l1") == "0")
        check("RPOP count", c.cmd("RPOP", "l1", "2") == ["c", "b"])
        check("LRANGE after pop", c.cmd("LRANGE", "l1", "0", "-1") == ["A"])
        check("RPUSH for LREM", c.cmd("RPUSH", "l1", "x", "A", "y", "A") == 5)
        check("LREM", c.cmd("LREM", "l1", "2", "A") == 2)
        check("LTRIM", c.cmd("LTRIM", "l1", "0", "1") == ("+", "OK"))
        check("LRANGE after LTRIM", c.cmd("LRANGE", "l1", "0", "-1") == ["x", "y"])

        # 6. Sets
        check("SADD", c.cmd("SADD", "s1", "a", "b", "c", "a") == 3)
        check("SADD s2", c.cmd("SADD", "s2", "b", "c", "d") == 3)
        check("TYPE set", c.cmd("TYPE", "s1") == ("+", "set"))
        check("SCARD", c.cmd("SCARD", "s1") == 3)
        check("SISMEMBER", c.cmd("SISMEMBER", "s1", "b") == 1)
        check("SMISMEMBER", c.cmd("SMISMEMBER", "s1", "a", "z", "c") == [1, 0, 1])
        check("SMEMBERS", set(c.cmd("SMEMBERS", "s1")) == {"a", "b", "c"})
        check("SUNION", set(c.cmd("SUNION", "s1", "s2")) == {"a", "b", "c", "d"})
        check("SINTER", set(c.cmd("SINTER", "s1", "s2")) == {"b", "c"})
        check("SDIFF", set(c.cmd("SDIFF", "s1", "s2")) == {"a"})
        check("SREM", c.cmd("SREM", "s1", "a", "nope") == 1)
        popped = c.cmd("SPOP", "s1", "2")
        check("SPOP count", set(popped) == {"b", "c"} and c.cmd("EXISTS", "s1") == 0)

        # 7. Sorted Sets (ZSet)
        check("ZADD", c.cmd("ZADD", "z1", "10", "ten", "5", "five", "20.5", "twenty", "10", "alpha") == 4)
        check("TYPE zset", c.cmd("TYPE", "z1") == ("+", "zset"))
        check("ZCARD", c.cmd("ZCARD", "z1") == 4)
        check("ZSCORE", c.cmd("ZSCORE", "z1", "twenty") == "20.5")
        check("ZRANGE", c.cmd("ZRANGE", "z1", "0", "-1") == ["five", "alpha", "ten", "twenty"])
        check("ZRANGE WITHSCORES", c.cmd("ZRANGE", "z1", "0", "1", "WITHSCORES") == ["five", "5", "alpha", "10"])
        check("ZREVRANGE", c.cmd("ZREVRANGE", "z1", "0", "1") == ["twenty", "ten"])
        check("ZRANK", c.cmd("ZRANK", "z1", "ten") == 2)
        check("ZREVRANK", c.cmd("ZREVRANK", "z1", "ten") == 1)
        check("ZRANGEBYSCORE", c.cmd("ZRANGEBYSCORE", "z1", "(5", "20") == ["alpha", "ten"])
        check("ZCOUNT", c.cmd("ZCOUNT", "z1", "-inf", "10") == 3)
        check("ZINCRBY", c.cmd("ZINCRBY", "z1", "100", "five") == "105")
        check("ZADD NX", c.cmd("ZADD", "z1", "NX", "1", "ten") == 0 and c.cmd("ZSCORE", "z1", "ten") == "10")
        check("ZPOPMIN", c.cmd("ZPOPMIN", "z1", "1") == ["alpha", "10"])
        check("ZPOPMAX", c.cmd("ZPOPMAX", "z1", "1") == ["five", "105"])
        check("ZREM", c.cmd("ZREM", "z1", "ten", "twenty") == 2 and c.cmd("EXISTS", "z1") == 0)

        # 8. Transactions (MULTI / EXEC / DISCARD)
        check("MULTI", c.cmd("MULTI") == ("+", "OK"))
        check("QUEUED 1", c.cmd("SET", "txk", "100") == ("+", "QUEUED"))
        check("QUEUED 2", c.cmd("INCRBY", "txk", "23") == ("+", "QUEUED"))
        check("QUEUED 3", c.cmd("GET", "txk") == ("+", "QUEUED"))
        check("EXEC", c.cmd("EXEC") == [("+", "OK"), 123, "123"])
        check("MULTI+DISCARD", c.cmd("MULTI") == ("+", "OK") and c.cmd("SET", "txk", "999") == ("+", "QUEUED") and c.cmd("DISCARD") == ("+", "OK") and c.cmd("GET", "txk") == "123")

        # 9. Pub/Sub (2 concurrent clients)
        sub = RespClient(port)
        check("SUBSCRIBE", sub.cmd("SUBSCRIBE", "news") == ["subscribe", "news", 1])
        check("PUBLISH", c.cmd("PUBLISH", "news", "breaking!") == 1)
        check("PUBSUB msg received", sub.read_reply() == ["message", "news", "breaking!"])
        check("UNSUBSCRIBE", sub.cmd("UNSUBSCRIBE", "news") == ["unsubscribe", "news", 0])
        sub.close()

        # 10. Multi-DB (SELECT / DBSIZE / FLUSHDB / FLUSHALL)
        check("SELECT 1", c.cmd("SELECT", "1") == ("+", "OK"))
        check("DB1 empty", c.cmd("DBSIZE") == 0)
        check("DB1 SET", c.cmd("SET", "only_db1", "yes") == ("+", "OK"))
        check("DB1 DBSIZE", c.cmd("DBSIZE") == 1)
        check("SELECT 0", c.cmd("SELECT", "0") == ("+", "OK"))
        check("DB0 isolated", c.cmd("GET", "only_db1") is None)
        check("SELECT 16 err", c.cmd("SELECT", "16")[0] == "-")
        check("FLUSHALL", c.cmd("FLUSHALL") == ("+", "OK") and c.cmd("DBSIZE") == 0)

        c.close()
    finally:
        stop_server(proc)

    # 11. AOF Persistence across restart
    aof_path = os.path.join(tempfile.gettempdir(), f"h0-redis-test-{os.getpid()}.aof")
    try:
        if os.path.exists(aof_path):
            os.remove(aof_path)
        p1, port1 = start_server([BIN, "0", "--appendonly", aof_path])
        try:
            c1 = RespClient(port1)
            check("AOF SET", c1.cmd("SET", "persist_k", "alive") == ("+", "OK"))
            check("AOF INCR", c1.cmd("INCR", "persist_c") == 1)
            check("AOF HSET", c1.cmd("HSET", "persist_h", "k", "v") == 1)
            check("AOF RPUSH", c1.cmd("RPUSH", "persist_l", "x", "y") == 2)
            check("AOF SADD", c1.cmd("SADD", "persist_s", "m1") == 1)
            check("AOF ZADD", c1.cmd("ZADD", "persist_z", "42", "ans") == 1)
            c1.close()
        finally:
            stop_server(p1)

        p2, port2 = start_server([BIN, "0", "--appendonly", aof_path])
        try:
            c2 = RespClient(port2)
            check("AOF replay GET", c2.cmd("GET", "persist_k") == "alive")
            check("AOF replay INCR", c2.cmd("GET", "persist_c") == "1")
            check("AOF replay HGET", c2.cmd("HGET", "persist_h", "k") == "v")
            check("AOF replay LRANGE", c2.cmd("LRANGE", "persist_l", "0", "-1") == ["x", "y"])
            check("AOF replay SISMEMBER", c2.cmd("SISMEMBER", "persist_s", "m1") == 1)
            check("AOF replay ZSCORE", c2.cmd("ZSCORE", "persist_z", "ans") == "42")
            c2.close()
        finally:
            stop_server(p2)
    finally:
        if os.path.exists(aof_path):
            os.remove(aof_path)

    # 12. Invalid CLI args rejected
    check("Invalid port >65535", subprocess.run([BIN, "99999"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0)
    check("Invalid port alpha", subprocess.run([BIN, "notaport"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0)

    print(f"ALL {passed} FULL REDIS TESTS PASSED (Strings, Hashes, Lists, Sets, ZSets, TX, Pub/Sub, Multi-DB, AOF)!")


if __name__ == "__main__":
    run_all_tests()
