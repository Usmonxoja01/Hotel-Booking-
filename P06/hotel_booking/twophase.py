"""P12b: a booking and its deposit committed together on TWO databases you own, with two-phase commit.
Phase 1: both databases PREPARE (promise they can commit). The coordinator writes its decision down.
Phase 2: both COMMIT PREPARED. If the coordinator dies in between, recover() finishes the job."""
import psycopg

from .db import connect
from .reservations import Accepted, BookingService, Invalid, Unavailable


class TwoPhaseBooking:
    def __init__(self, hotel_dsn: str, payments_dsn: str):
        self.hotel_dsn, self.payments_dsn = hotel_dsn, payments_dsn

    def book(self, booking: BookingService, name, email, room, check_in, check_out, amount_eur: int, *,
             crash_after_prepare: bool = False, on_crash=None):
        problem = booking._validate(name, email, room, check_in, check_out)
        if problem:
            return Invalid(problem)
        rid = booking.store.next_id()
        h, p = connect(self.hotel_dsn, autocommit=True), connect(self.payments_dsn, autocommit=True)
        prepared_h = False
        try:
            h.execute("BEGIN")
            try:
                h.execute("INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status) "
                          "VALUES (%s,%s,%s,%s,%s,%s,'Confirmed')", (rid, name, email, room, check_in, check_out))
            except psycopg.errors.ExclusionViolation:
                h.execute("ROLLBACK")
                return Unavailable()
            h.execute(f"PREPARE TRANSACTION 'h-{rid}'")                       # phase 1, hotel database
            prepared_h = True
            p.execute("BEGIN")
            p.execute("INSERT INTO payments (reservation_id, amount_eur, status) VALUES (%s,%s,'Charged')", (rid, amount_eur))
            p.execute(f"PREPARE TRANSACTION 'p-{rid}'")                       # phase 1, payments database
        except Exception:
            if prepared_h:
                h.execute(f"ROLLBACK PREPARED 'h-{rid}'")
            elif not h.closed:
                try:
                    h.execute("ROLLBACK")
                except Exception:
                    pass
            raise
        else:
            h.execute("INSERT INTO decisions (gid, decision) VALUES (%s, 'commit')", (rid,))   # the decision, on disk
            if crash_after_prepare:
                (on_crash or (lambda: None))()
                return Accepted(rid, "Confirmed")                              # unreachable when on_crash exits
            h.execute(f"COMMIT PREPARED 'h-{rid}'")                            # phase 2
            p.execute(f"COMMIT PREPARED 'p-{rid}'")
            return Accepted(rid, "Confirmed")
        finally:
            h.close()
            p.close()

    def recover(self) -> list[str]:
        """Finish every transaction that was prepared and never completed: commit if the decision says commit,
        otherwise roll back."""
        finished = []
        with connect(self.hotel_dsn, autocommit=True) as h, connect(self.payments_dsn, autocommit=True) as p:
            for (gid,) in h.execute("SELECT gid FROM pg_prepared_xacts WHERE database = current_database() "
                                    "AND gid LIKE 'h-%'").fetchall():
                rid = gid[2:]
                row = h.execute("SELECT decision FROM decisions WHERE gid = %s", (rid,)).fetchone()
                verb = "COMMIT PREPARED" if row and row[0] == "commit" else "ROLLBACK PREPARED"
                h.execute(f"{verb} '{gid}'")
                try:
                    p.execute(f"{verb} 'p-{rid}'")
                except psycopg.errors.UndefinedObject:
                    pass                                                       # already finished
                finished.append(f"{rid}:{verb.split()[0].lower()}")
        return finished
