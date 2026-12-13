"""P08: send N searches to the running app, print average and p95, then what GET /stats counted.
   python tools/measure.py [--n 1000] [--check-in 2026-11-12] [--check-out 2026-11-14] [--url http://localhost:5080]"""
import argparse
import json
import statistics
import time
import urllib.request


def get(url):
    with urllib.request.urlopen(url) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:5080")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--check-in", default="2026-11-12")
    ap.add_argument("--check-out", default="2026-11-14")
    a = ap.parse_args()
    before = get(f"{a.url}/stats")
    times = []
    for _ in range(a.n):
        t = time.perf_counter()
        get(f"{a.url}/rooms/available?checkIn={a.check_in}&checkOut={a.check_out}")
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    after = get(f"{a.url}/stats")
    print(f"{a.n} searches {a.check_in}..{a.check_out}")
    print(f"average {statistics.mean(times):.2f} ms   p95 {times[int(len(times) * 0.95) - 1]:.2f} ms   max {times[-1]:.2f} ms")
    print("GET /stats counted:", {k: after[k] - before[k] for k in ("searches", "cache_hits", "cache_misses", "db_queries")})


if __name__ == "__main__":
    main()
