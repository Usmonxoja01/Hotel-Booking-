# The confirmation that is never sent — and the outbox (P12c steps 1–2)

## Part 1: kill the app right after a booking (in-memory queue, `HOTEL_NOTIFY=queue`, email made slow with `HOTEL_EMAIL_DELAY=3`)
```text
POST maya-r7.json                       -> 201 {"id":"R101","status":"Confirmed"}
kill -9 <app>  (0.5 s later, email still waiting in the queue)
select id, status from reservations     -> R101 | Confirmed
select count(*) from emails             -> 0      <- no email, ever
select count(*) from outbox             -> 0      <- and nothing anywhere knows one was owed
```
The booking is real; the email lived only in the memory of a process that no longer exists.

## Part 2: the outbox (`HOTEL_NOTIFY=outbox`, relay sleeps 3 s between runs)
The note is a row in `outbox`, written **in the booking's own transaction** (all or nothing). A **relay** reads unpublished rows, **publishes first** to the broker stream `notes`, **marks second**. The **email service** reads the stream through a consumer group, skips any `message_id` already in the `emails` table (primary key), writes the email, then acknowledges.
```text
POST maya-r7.json                       -> 201
kill -9 <app>  (0.5 s later, before the relay's next run)
select id, topic, published from outbox -> 7 | notes | f     <- the note survived
select count(*) from emails             -> 0
--- restart the app
select id, published from outbox        -> 7 | t
select message_id, to_addr from emails  -> confirm-R101 | maya@example.com
redis-cli -p 6380 xlen notes            -> 1
```
## Why publish first, mark second
If the relay dies **between** publish and mark, the note is published **again** after restart. That is *at-least-once*: it can duplicate, never lose. The email service makes the duplicate harmless: `INSERT … ON CONFLICT (message_id) DO NOTHING`. Test: `test_3_crash_between_publish_and_mark_publishes_twice_but_one_email_is_sent` (stream has 2 messages, 1 email sent, 1 duplicate skipped).

Broker: a **second Redis** with `appendonly yes` and `appendfsync always` (`docker-compose.yml`): the cache may forget, the broker may not.
