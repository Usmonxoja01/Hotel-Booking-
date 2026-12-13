"""P09: two guests book R7 at the same moment. Give one URL, or two URLs to hit two copies of the app.
   python tools/race_http.py [http://localhost:5080 [http://localhost:5081]]"""
import json
import sys
import threading
import urllib.error
import urllib.request

urls = sys.argv[1:] or ["http://localhost:5080"]
guests = [("Maya", "2026-11-12", "2026-11-14"), ("Omar", "2026-11-13", "2026-11-15")]
barrier = threading.Barrier(len(guests))
results = []


def book(i, name, ci, co):
    body = json.dumps({"guestName": name, "guestEmail": f"{name.lower()}@example.com", "room": "R7",
                       "checkIn": ci, "checkOut": co}).encode()
    req = urllib.request.Request(urls[i % len(urls)] + "/reservations", data=body, headers={"Content-Type": "application/json"})
    barrier.wait()                                  # both requests leave at the same moment
    try:
        with urllib.request.urlopen(req) as r:
            results.append((name, r.status, json.loads(r.read()).get("id")))
    except urllib.error.HTTPError as e:
        results.append((name, e.code, None))


ts = [threading.Thread(target=book, args=(i, *g)) for i, g in enumerate(guests)]
[t.start() for t in ts]; [t.join() for t in ts]
for r in sorted(results):
    print(r)
print("Double booking!" if sum(r[1] == 201 for r in results) > 1 else "OK: at most one guest got the room")
