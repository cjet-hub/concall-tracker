"""What has been said so far: rebuilt from the saved calls every time, so it can never drift from them."""

from . import quarters as Q
from .store import DATA, write_json
from .summary import calls as saved_calls, is_stale

OPEN = ("open", "on_track", "delayed", "not_mentioned")


def calls(ticker, before=None):
    """Saved calls, oldest first; only those before the given quarter if one is named."""
    return [c for c in saved_calls(ticker) if not before or Q.period_end(c["quarter"]) < Q.period_end(before)]


def build(saved):
    """(guidance still standing by key, all promises by id) after the given calls."""
    guidance, promises = {}, {}
    for c in saved:
        for g in c["guidance"]:
            if g["status"] == "not_repeated":
                continue  # still stands: compare with it if it ever comes back
            if g["status"] in ("quietly_dropped", "replaced", "period_ended"):
                guidance.pop(g["key"], None)
            else:
                guidance[g["key"]] = {k: g.get(k) for k in ("key", "metric", "label", "value", "period", "evidence")} | {"quarter": c["quarter"]}
        for p in c["new_promises"]:
            promises[p["id"]] = {**p, "made": c["quarter"], "status": "open", "history": []}
        for u in [] if is_stale(c, saved) else c["promise_updates"]:
            p = promises.get(u["id"])
            if not p:
                continue
            p["history"].append({"quarter": c["quarter"], **{k: u.get(k) for k in ("status", "note", "evidence", "verified", "check_note")}})
            if u["status"] != "not_mentioned" or p["status"] == "open":
                p["status"] = u["status"]
            p["last_update"] = c["quarter"]
            if u.get("new_due_quarter"):
                p["due_quarter"] = u["new_due_quarter"]
    if saved:
        latest = Q.period_end(saved[-1]["quarter"])
        for p in promises.values():
            due = p.get("due_quarter")
            p["overdue"] = bool(due and p["status"] in OPEN and Q.period_end(due) <= latest)
    return guidance, promises


def save_promises(ticker):
    _, promises = build(calls(ticker))
    write_json(DATA / ticker / "promises.json", {"ticker": ticker, "promises": list(promises.values())})
    return promises
