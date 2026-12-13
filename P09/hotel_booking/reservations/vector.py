"""P12c: a version vector, one counter per machine. Tells 'newer', 'older' and 'at the same time'."""

NEWER, OLDER, EQUAL, CONCURRENT = "newer", "older", "equal", "concurrent"


def compare(a: dict, b: dict) -> str:
    """How does vector `a` relate to vector `b`?"""
    machines = set(a) | set(b)
    a_ahead = any(a.get(m, 0) > b.get(m, 0) for m in machines)
    b_ahead = any(b.get(m, 0) > a.get(m, 0) for m in machines)
    if a_ahead and b_ahead:
        return CONCURRENT
    if a_ahead:
        return NEWER
    if b_ahead:
        return OLDER
    return EQUAL


def merge(a: dict, b: dict) -> dict:
    return {m: max(a.get(m, 0), b.get(m, 0)) for m in set(a) | set(b)}
