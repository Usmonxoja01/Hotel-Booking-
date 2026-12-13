"""Notifications context: internal code. Only the wiring and the tests may import this file."""
import json
import logging
import queue
import threading
import time

import redis

from ..db import connect
from .messages import Confirmation

log = logging.getLogger("notifications")


# ---------- senders (P04: a new channel is a new class, BookingService does not change) ----------
class EmailSender:
    def __init__(self):
        self.sent: list[Confirmation] = []

    def send(self, message: Confirmation) -> None:
        self.sent.append(message)
        log.info("EMAIL to %s: %s", message.guest_email, message.body())


class SmsSender:
    def __init__(self):
        self.sent: list[Confirmation] = []

    def send(self, message: Confirmation) -> None:
        self.sent.append(message)
        log.info("SMS for %s: booking %s confirmed", message.guest_name, message.reservation_id)


class MultiSender:
    def __init__(self, *senders):
        self._senders = senders

    def send(self, message: Confirmation) -> None:
        for s in self._senders:
            s.send(message)


class QueueNotifier:
    """P10: the confirmation goes on a bounded in-memory queue; a worker thread sends it.
    If the queue is full the message is dropped and counted (this is the weakness P12c removes)."""

    def __init__(self, sender, max_size: int = 100):
        self._sender = sender
        self._q: queue.Queue = queue.Queue(maxsize=max_size)
        self.dropped = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def send(self, message: Confirmation) -> None:
        try:
            self._q.put_nowait(message)
        except queue.Full:
            self.dropped += 1
            log.warning("queue full, dropped %s", message.reservation_id)

    def _work(self):
        while not self._stop.is_set():
            try:
                msg = self._q.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self._sender.send(msg)
            except Exception:
                log.exception("sender failed")

    def drain(self, timeout: float = 2.0):
        end = time.monotonic() + timeout
        while not self._q.empty() and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.05)

    def close(self):
        self._stop.set()


# ---------- brokers (P12c) ----------
class InMemoryBroker:
    """Same behaviour as the Redis stream for the tests: a message stays until acknowledged."""

    def __init__(self):
        self._lock = threading.Lock()
        self._seq = 0
        self.streams: dict[str, list[tuple[str, dict]]] = {}
        self._acked: dict[tuple[str, str], set] = {}

    def publish(self, stream, payload):
        with self._lock:
            self._seq += 1
            mid = f"{self._seq}-0"
            self.streams.setdefault(stream, []).append((mid, payload))
            return mid

    def read(self, stream, group, consumer, count=10, block_ms=0):
        with self._lock:
            acked = self._acked.setdefault((stream, group), set())
            return [(m, p) for m, p in self.streams.get(stream, []) if m not in acked][:count]

    def ack(self, stream, group, message_id):
        with self._lock:
            self._acked.setdefault((stream, group), set()).add(message_id)


class RedisBroker:
    """A Redis stream with a consumer group. Unacknowledged messages are delivered again."""

    def __init__(self, url: str):
        self._r = redis.Redis.from_url(url, decode_responses=True)

    def publish(self, stream, payload):
        return self._r.xadd(stream, {"data": json.dumps(payload)})

    def _ensure(self, stream, group):
        try:
            self._r.xgroup_create(stream, group, id="0", mkstream=True)
        except redis.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

    def read(self, stream, group, consumer, count=10, block_ms=0):
        self._ensure(stream, group)
        # first the messages this group was given but never acknowledged, then new ones
        out = self._r.xreadgroup(group, consumer, {stream: "0"}, count=count)
        entries = out[0][1] if out else []
        if not entries:
            out = self._r.xreadgroup(group, consumer, {stream: ">"}, count=count, block=block_ms or None)
            entries = out[0][1] if out else []
        return [(mid, json.loads(f["data"])) for mid, f in entries]

    def ack(self, stream, group, message_id):
        self._r.xack(stream, group, message_id)


# ---------- the relay: outbox table -> broker ----------
class OutboxRelay:
    """Publish first, mark second. A crash between the two publishes the note again (at-least-once);
    the email service skips what it has already handled."""

    def __init__(self, source, broker, stream: str = "notes"):
        self._source, self._broker, self._stream = source, broker, stream
        self.crash_before_mark = False          # test switch
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self) -> int:
        n = 0
        for outbox_id, payload in self._source.fetch_unpublished(100):
            self._broker.publish(self._stream, payload)
            if self.crash_before_mark:
                raise RuntimeError("simulated crash between publish and mark")
            self._source.mark_published(outbox_id)
            n += 1
        return n

    def start(self, interval: float = 0.2):
        def loop():
            while not self._stop.is_set():
                try:
                    self.run_once()
                except Exception:
                    log.exception("relay failed, will retry")
                time.sleep(interval)
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()


# ---------- the email service: broker -> mailbox ----------
class InMemoryEmailLog:
    def __init__(self):
        self._lock = threading.Lock()
        self.rows: dict[str, tuple[str, str]] = {}

    def record_if_new(self, message_id, to_addr, body) -> bool:
        with self._lock:
            if message_id in self.rows:
                return False
            self.rows[message_id] = (to_addr, body)
            return True


class PostgresEmailLog:
    def __init__(self, dsn: str):
        self._dsn = dsn

    def record_if_new(self, message_id, to_addr, body) -> bool:
        with connect(self._dsn) as c:
            cur = c.execute("INSERT INTO emails (message_id, to_addr, body) VALUES (%s,%s,%s) "
                            "ON CONFLICT (message_id) DO NOTHING", (message_id, to_addr, body))
            return cur.rowcount == 1


class EmailService:
    STREAM, GROUP = "notes", "email-service"

    def __init__(self, broker, email_log, sender=None, consumer: str = "email-1"):
        self._broker, self._log, self._sender, self._consumer = broker, email_log, sender, consumer
        self.duplicates_skipped = 0
        self._stop = threading.Event()

    def run_once(self, block_ms: int = 0) -> int:
        handled = 0
        for mid, payload in self._broker.read(self.STREAM, self.GROUP, self._consumer, 10, block_ms):
            msg = Confirmation.from_dict(payload)
            if self._log.record_if_new(msg.message_id, msg.guest_email, msg.body()):
                if self._sender:
                    self._sender.send(msg)
                handled += 1
            else:
                self.duplicates_skipped += 1
            self._broker.ack(self.STREAM, self.GROUP, mid)
        return handled

    def start(self, interval: float = 0.2):
        def loop():
            while not self._stop.is_set():
                try:
                    self.run_once()
                except Exception:
                    log.exception("email service failed, will retry")
                time.sleep(interval)
        threading.Thread(target=loop, daemon=True).start()

    def stop(self):
        self._stop.set()
