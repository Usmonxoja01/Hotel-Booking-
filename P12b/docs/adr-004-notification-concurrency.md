# ADR-004: The confirmation email goes on a bounded queue
**Status:** accepted for P10, **superseded by ADR-008** for delivery guarantees

**Context.** Sending an email inside the booking request makes the guest wait for the mail server, and a slow mail server slows every booking.

**Decision.** `BookingService` saves the booking, then hands a `Confirmation` to a `QueueNotifier`: a bounded in-memory queue (100 messages) and one worker thread. A failure of the sender is logged and never undoes the booking (R6).

**Consequences.** Booking time no longer depends on the mail server. **Costs:** when the queue is full the message is dropped and counted (`QueueNotifier.dropped`, tested); when the app dies the queue is gone — nobody knows an email was owed. Both are fixed by the outbox in P12c (ADR-008).
