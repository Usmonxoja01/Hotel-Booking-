# Business areas (bounded contexts) — P05

## Words
Room, Stay (check-in … check-out), Night, Guest, Booking/Reservation, Deposit, Payment, Refund, Confirmed, Pending, Cancelled,
Paid, Declined, Confirmation, Email, SMS, Sent, Idempotency-Key, Outbox.

## The four contexts
| Context | Its job | Public contract (code) |
|---------|---------|------------------------|
| **Rooms** | Knows which rooms exist, their kind and price per night. | `Room`, `RoomCatalog` |
| **Reservations** | Owns the booking rule: one room, one night, at most one guest. Search, book, cancel, view. | `BookingService`, `ReservationStore`, results |
| **Payments** | Takes and returns the deposit (120 EUR a night). Talks to the card company. | `PaymentGateway`, `deposit_for`, `PaymentDeclined`, `RefundRefused` |
| **Notifications** | Tells the guest what happened (email, SMS). | `Confirmation`, `Notifier`, `Broker`, `OutboxSource`, `EmailLog` |

## Same word, different meaning
| Word | Rooms | Reservations | Payments | Notifications |
|------|-------|--------------|----------|---------------|
| Room | A thing with a kind and a price | An id on a booking (`R7`) | — | A word in the message text |
| Cancel | Room taken out of service | A booking is cancelled, nights free again | A payment is refunded | — |
| Confirmed / Paid / Sent | — | Confirmed = booking is final | Paid = card company took the money | Sent = message left the building |

## Rule owners
| Rule | Owner | Why |
|------|-------|-----|
| One room, one night, at most one guest | **Reservations** (enforced by the database) | The data about bookings lives there; nobody else can break it. |
| A deposit is 120 EUR a night | **Payments** | A money rule. |
| Room prices and kinds | **Rooms** | It is the only context that owns room data. |
| A retry with the same key gets the first answer | **Reservations** | It is about booking requests. |
| A failed email never loses a booking | **Reservations** (the booking is saved first) | The booking must not depend on Notifications. |
| An email is sent once per message id | **Notifications** | The email service owns its mailbox. |
| Refund when a hold expires after a charge | **Reservations' saga**, executed by **Payments** | The decision is about the booking; the money move is Payments'. |
| Wording of the confirmation | **Notifications** | Presentation. |

## Between contexts (what crosses each border)
| From → To | Question or event | Fields |
|-----------|-------------------|--------|
| Reservations → Rooms | *Question:* does room X exist? what rooms are there? | `room_id` → `Room(id, kind, price_per_night)` |
| Reservations → Notifications | *Event:* booking confirmed | `Confirmation(reservation_id, guest_name, guest_email, room, check_in, check_out)` as plain strings |
| App (saga) → Payments | *Question:* charge reference R for N euro | `reference, amount_eur, guest_email` → `payment_ref` or `PaymentDeclined` |
| App (saga) → Payments | *Command:* refund | `payment_ref` → ok or `RefundRefused` |

Arrows that must **not** exist: Notifications → Reservations (it gets plain strings, never the `Reservation` class), Payments → anything, Rooms → anything. `test_contracts.py` checks this.
