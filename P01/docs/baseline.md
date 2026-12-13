# Ticket app baseline (fictional)
Organiser Claire receives concert requests by message. She needs an app with an accurate confirmed-booking list.

## People and scope
| Person | Needs |
|--------|-------|
| Claire (organiser) | An accurate list of confirmed bookings |
| Alex, Emma (customers) | An honest answer: do I have a ticket? |
**In scope (version 1):** 20 unnumbered tickets per concert, one ticket per customer, no payment. **Out of scope:** seat numbers, payment, real concert data.

## Three actions
1. See availability of a concert. 2. Request one ticket. 3. Check a saved result later (My bookings).

## Two rules
- R1: never confirm more than 20 tickets per concert. - R2: one ticket per customer per concert.

## Three quality concerns
| Concern | Example |
|---------|---------|
| Correctness | Alex and Emma click for the last ticket at once: one is confirmed, the other sees *Sold out*; the final count is 20. |
| Reliability | The reply is lost after the booking is saved: My bookings still shows it. |
| Clarity | Every result message says whether a booking exists and what to do next. |

## Sketch
```
[Concert page] --Book--> [Result: Confirmed | Sold out] --> [My bookings]
```
## Shared terms
Concert, request (a click asks), confirmed booking (the saved result), sold out, scope, requirement, quality concern.
