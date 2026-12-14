"""Indian fiscal quarters (April to March): 30 Sep 2026 is the end of Q2FY27."""

import re
from datetime import date, timedelta

_END = {1: (6, 30), 2: (9, 30), 3: (12, 31), 4: (3, 31)}
_LABEL = re.compile(r"^Q([1-4])FY(\d{2})$")


def label(period_end: date) -> str:
    q = {6: 1, 9: 2, 12: 3, 3: 4}[period_end.month]
    fy = period_end.year if period_end.month == 3 else period_end.year + 1
    return f"Q{q}FY{fy % 100:02d}"


def period_end(quarter: str) -> date:
    m = _LABEL.match(quarter)
    if not m:
        raise ValueError(f"Not a quarter: {quarter!r} (expected e.g. Q2FY27)")
    q, fy = int(m[1]), 2000 + int(m[2])
    month, day = _END[q]
    return date(fy if q == 4 else fy - 1, month, day)


def last_ended_before(d: date) -> str:
    """The latest quarter that had already ended on day d. A call or result on d is about this quarter."""
    ends = [date(y, m, dd) for y in (d.year - 1, d.year) for m, dd in _END.values()]
    return label(max(e for e in ends if e < d))


def previous(quarter: str) -> str:
    end = period_end(quarter)
    return last_ended_before(end - timedelta(days=1))


def last_n(n: int, today: date) -> list:
    """Newest first."""
    out = [last_ended_before(today)]
    while len(out) < n:
        out.append(previous(out[-1]))
    return out
