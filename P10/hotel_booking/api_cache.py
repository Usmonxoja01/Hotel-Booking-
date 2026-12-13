"""P08: cache-aside for the search. PostgreSQL stays the source of truth; booking never reads the cache."""
import json
import threading
import time

import redis

VERSION_KEY = "availability:version"


class InMemoryCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._data: dict[str, tuple[float, str]] = {}
        self._version = 0

    def get(self, key):
        with self._lock:
            item = self._data.get(key)
            if item and item[0] > time.monotonic():
                return item[1]
            return None

    def set(self, key, value, ttl):
        with self._lock:
            self._data[key] = (time.monotonic() + ttl, value)

    def version(self) -> int:
        return self._version

    def bump(self) -> int:
        with self._lock:
            self._version += 1
            return self._version

    def clear(self):
        with self._lock:
            self._data.clear()


class NoCache:
    """P08 step 1: the app without a cache, to measure the 'before'."""
    def get(self, key): return None
    def set(self, key, value, ttl): pass
    def version(self) -> int: return 0
    def bump(self) -> int: return 0
    def clear(self): pass


class RedisCache:
    def __init__(self, url: str):
        self._r = redis.Redis.from_url(url, decode_responses=True, socket_timeout=1)

    def get(self, key):
        return self._r.get(key)

    def set(self, key, value, ttl):
        self._r.set(key, value, ex=ttl)

    def version(self) -> int:
        return int(self._r.get(VERSION_KEY) or 0)

    def bump(self) -> int:
        return int(self._r.incr(VERSION_KEY))

    def clear(self):
        self._r.flushdb()


class AvailabilityCache:
    """Key availability:v{version}:{checkIn}:{checkOut}, TTL 30 s. A change raises the version, so every
    old key is never asked for again (and expires by itself)."""

    def __init__(self, backend, stats, ttl: int = 30):
        self.backend, self.stats, self.ttl = backend, stats, ttl

    def get_or_load(self, check_in: str, check_out: str, loader):
        key = None
        try:
            key = f"availability:v{self.backend.version()}:{check_in}:{check_out}"
            hit = self.backend.get(key)
            if hit is not None:
                self.stats.add("cache_hits")
                return json.loads(hit)
        except Exception:                      # a broken cache must never break the search
            key = None
        self.stats.add("cache_misses")
        value = loader()
        if key:
            try:
                self.backend.set(key, json.dumps(value), self.ttl)
            except Exception:
                pass
        return value

    def invalidate(self):
        try:
            self.backend.bump()
        except Exception:
            pass
