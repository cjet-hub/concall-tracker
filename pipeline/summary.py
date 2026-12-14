"""Small conclusions drawn from saved calls, shared by the viewer and the email. No internet, no AI."""

from . import quarters as Q
from .store import DATA, read_json

CHANGES = ("raised", "cut", "quietly_dropped", "replaced")


def calls(ticker):
    """Saved calls, oldest first."""
    out = [read_json(p) for p in (DATA / ticker / "calls").glob("Q*.json")]
    return sorted((c for c in out if c), key=lambda c: Q.period_end(c["quarter"]))


def promises(ticker):
    return (read_json(DATA / ticker / "promises.json") or {}).get("promises", [])


def direction(call):
    """('up' | 'flat' | 'down' | None, counts). A simple count: raised against cut and quietly dropped."""
    n = {s: sum(g["status"] == s for g in call["guidance"]) for s in
         ("new", "raised", "maintained", "cut", "quietly_dropped", "replaced")}
    if not call.get("previous_call"):
        return None, n  # nothing to compare with
    score = n["raised"] - n["cut"] - n["quietly_dropped"]
    return ("up" if score > 0 else "down" if score < 0 else "flat"), n


def bad_flags(call):
    return [f for f in call["red_flags"] if f.get("direction") != "positive"]


def missed(ticker):
    return [p for p in promises(ticker) if p["status"] == "missed"]


def is_stale(call, saved):
    """True if calls before this one were added or re-read since, so its comparisons are out of date."""
    earlier = {c["quarter"]: c["read_at"] for c in saved if Q.period_end(c["quarter"]) < Q.period_end(call["quarter"])}
    if "compared_with" not in call:
        return call.get("previous_call") != (max(earlier, key=Q.period_end) if earlier else None)
    return call["compared_with"] != earlier


def page_link(source, page=None):
    url = (source or {}).get("url") or ""
    if not url.startswith("https://"):
        return None
    page = page or (source or {}).get("page")
    return f"{url}#page={int(page)}" if page else url
