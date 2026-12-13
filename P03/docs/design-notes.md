# Design notes

# P03 design notes
**Step 1 — why design first.** Drawing is cheaper than coding: a wrong box costs a minute, a wrong class costs a week. The diagram is where the team agrees *before* the code exists.
**Step 8 — what went wrong in the race.** Two requests both checked "is R7 free?" before either saved. Both got *Accepted*; the same room was sold twice. The check and the save are two steps (`interleaving.md`). `python main.py --race` is the in-process version of it.

