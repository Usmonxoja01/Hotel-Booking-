"""The web API (P07). Lives outside the four modules: it only translates HTTP to the booking contract."""
import hashlib
import threading
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from flask import Flask, Response, jsonify, make_response, request, send_file

from .payments import deposit_for
from .reservations import Accepted, BookingService, Invalid, KeyConflict, Unavailable
from .saga import PaymentFailed

COOKIE = "hotel-wrote-at"
WINDOW_SECONDS = 5.0


class Stats:
    def __init__(self):
        self._lock = threading.Lock()
        self.counts = {"searches": 0, "cache_hits": 0, "cache_misses": 0, "db_queries": 0,
                       "reads_primary": 0, "reads_replica": 0}

    def add(self, name, n=1):
        with self._lock:
            self.counts[name] += n

    def snapshot(self):
        with self._lock:
            return dict(self.counts)


class CountingStore:
    """Counts the queries the search sends to the database (P08). Everything else passes through."""

    def __init__(self, inner, stats: Stats):
        self._inner, self._stats = inner, stats

    def booked_rooms(self, *a):
        self._stats.add("db_queries")
        return self._inner.booked_rooms(*a)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class CountingCatalog:
    def __init__(self, inner, stats: Stats):
        self._inner, self._stats = inner, stats

    def all_rooms(self):
        self._stats.add("db_queries")
        return self._inner.all_rooms()

    def __getattr__(self, name):
        return getattr(self._inner, name)


class ReadYourWrites:
    """P12: a guest who wrote less than 5 seconds ago reads from the primary; everyone else from the replica."""

    def __init__(self, window: float = WINDOW_SECONDS, clock=time.time):
        self.window, self.clock = window, clock

    def use_primary(self, cookie_value: str | None) -> bool:
        try:
            return cookie_value is not None and self.clock() - float(cookie_value) < self.window
        except ValueError:
            return False

    def stamp(self) -> str:
        return f"{self.clock():.3f}"


@dataclass
class ApiContext:
    booking: BookingService
    cache: object                       # AvailabilityCache
    stats: Stats
    replica_store: object | None = None
    saga: object | None = None
    twophase: object | None = None
    deposit_mode: str = "none"          # none | saga | 2pc
    invalidate: bool = True             # False only for the "stale result" experiment (P08 step 5)
    ryw: ReadYourWrites = None


def _room_json(r):
    return {"id": r.id, "kind": r.kind, "pricePerNight": r.price_per_night}


def _res_json(r):
    return {"id": r.id, "guestName": r.guest_name, "guestEmail": r.guest_email, "room": r.room,
            "checkIn": r.check_in.isoformat(), "checkOut": r.check_out.isoformat(), "status": r.status,
            "specialRequest": r.special_request, "specialVector": r.special_vector}


def _bad(msg, status=400):
    return jsonify({"error": msg}), status


def create_app(ctx: ApiContext) -> Flask:
    app = Flask(__name__)
    ctx.ryw = ctx.ryw or ReadYourWrites()
    booking = ctx.booking

    @app.get("/rooms/available")
    def search():
        try:
            ci, co = date.fromisoformat(request.args["checkIn"]), date.fromisoformat(request.args["checkOut"])
        except (KeyError, ValueError):
            return _bad("checkIn and checkOut are required, format YYYY-MM-DD")
        if co <= ci:
            return _bad("checkOut must be after checkIn")
        try:
            limit = min(int(request.args.get("limit", 50)), 200)
        except ValueError:
            return _bad("limit must be a number")
        after = request.args.get("after", "")
        ctx.stats.add("searches")
        rooms = ctx.cache.get_or_load(ci.isoformat(), co.isoformat(),
                                      lambda: [_room_json(r) for r in booking.search(ci, co)])
        rooms = sorted((r for r in rooms if r["id"] > after), key=lambda r: r["id"])
        page = rooms[:limit]
        return jsonify({"rooms": page, "next": page[-1]["id"] if len(rooms) > limit else None})

    @app.post("/reservations")
    def book():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _bad("body must be a JSON object")
        try:
            name, email, room = data["guestName"], data["guestEmail"], data["room"]
            ci, co = date.fromisoformat(data["checkIn"]), date.fromisoformat(data["checkOut"])
        except (KeyError, ValueError, TypeError):
            return _bad("guestName, guestEmail, room, checkIn, checkOut are required (dates as YYYY-MM-DD)")
        key = request.headers.get("Idempotency-Key")
        idem = (key, hashlib.sha256(f"{name}|{email}|{room}|{ci}|{co}".encode()).hexdigest()) if key else None

        if ctx.deposit_mode == "saga" and ctx.saga:
            result = ctx.saga.book(name, email, room, ci, co, idem)
        elif ctx.deposit_mode == "2pc" and ctx.twophase:
            result = ctx.twophase.book(booking, name, email, room, ci, co, deposit_for((co - ci).days))
        else:
            result = booking.reserve(name, email, room, ci, co, idem=idem)

        if isinstance(result, Accepted):
            if ctx.invalidate and not result.replayed:
                ctx.cache.invalidate()
            body = {"id": result.reservation_id, "status": result.status}
            if ctx.deposit_mode != "none":
                body["depositEur"] = deposit_for((co - ci).days)
            resp = make_response(jsonify(body), 201)
            resp.headers["Location"] = f"/reservations/{result.reservation_id}"
            if result.replayed:
                resp.headers["Idempotent-Replayed"] = "true"
            resp.set_cookie(COOKIE, ctx.ryw.stamp())
            return resp
        if isinstance(result, Unavailable):
            return _bad(result.reason, 409)
        if isinstance(result, KeyConflict):
            return _bad(result.reason, 422)
        if isinstance(result, PaymentFailed):
            return _bad(result.reason, 402)
        if isinstance(result, Invalid):
            return _bad(result.reason, 400)
        return _bad("unexpected", 500)

    @app.delete("/reservations/<rid>")
    def cancel(rid):
        if not booking.cancel(rid):
            return _bad(f"reservation {rid} not found or already cancelled", 404)
        if ctx.invalidate:
            ctx.cache.invalidate()
        resp = make_response("", 204)
        resp.set_cookie(COOKIE, ctx.ryw.stamp())
        return resp

    @app.get("/reservations/<rid>")
    def view(rid):
        primary = ctx.replica_store is None or ctx.ryw.use_primary(request.cookies.get(COOKIE))
        ctx.stats.add("reads_primary" if primary else "reads_replica")
        store = booking.store if primary else ctx.replica_store
        res = store.get(rid)
        return _bad(f"reservation {rid} not found", 404) if res is None else jsonify(_res_json(res))

    @app.patch("/reservations/<rid>/special-request")
    def special_request(rid):
        data = request.get_json(silent=True) or {}
        vector = data.get("vector")
        if not isinstance(data.get("text"), str) or not isinstance(vector, dict):
            return _bad("text (string) and vector (object of machine: counter) are required")
        how, res = booking.edit_special_request(rid, data["text"], vector)
        if how == "not-found":
            return _bad(f"reservation {rid} not found", 404)
        code = {"accepted": 200, "refused": 409, "clash": 202}[how]
        return jsonify({"result": how, "specialRequest": res.special_request, "specialVector": res.special_vector}), code

    @app.get("/clashes")
    def clashes():
        return jsonify(booking.store.clashes())

    @app.get("/intray")
    def intray():
        return jsonify(booking.store.intray())

    @app.get("/stats")
    def stats():
        return jsonify(ctx.stats.snapshot())

    @app.get("/openapi.yaml")
    def openapi():
        path = Path(__file__).resolve().parent.parent / "docs" / "openapi.yaml"
        return send_file(path, mimetype="application/yaml") if path.exists() else _bad("no contract file", 404)

    return app
