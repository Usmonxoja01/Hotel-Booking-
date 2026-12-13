"""P11 step 6: retry with exponential backoff, full jitter and a deadline (no retry storm)."""
import random
import time


class RetryGaveUp(Exception):
    pass


def retry(fn, *, retry_on=(Exception,), base=0.1, cap=2.0, attempts=8, deadline=5.0,
          sleep=time.sleep, rand=random.random, clock=time.monotonic):
    """Call fn() until it returns. Between tries wait random(0, min(cap, base * 2**n)) seconds (full jitter),
    so clients that failed together do not come back together. Stop at `attempts` or when the deadline
    would be passed: a retry loop must always end."""
    start = clock()
    last = None
    for n in range(attempts):
        try:
            return fn()
        except retry_on as e:
            last = e
        if n == attempts - 1:
            break                                  # no point waiting after the last try
        wait = rand() * min(cap, base * (2 ** n))
        if clock() - start + wait > deadline:
            break
        sleep(wait)
    raise RetryGaveUp(f"gave up after the deadline or {attempts} attempts") from last
