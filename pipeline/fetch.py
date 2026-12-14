"""Find a company's documents and download the transcripts we need. Recorded in data/<TICKER>/documents.json."""

from datetime import date, datetime

from . import pdfs, sources, web
from . import quarters as Q
from .store import documents_path, read_json, write_json

NONE_PUBLISHED_AFTER_DAYS = 30
RESULTS_LATE_AFTER_DAYS = 75  # results must be filed within 45 to 60 days of quarter end

# Transcript status, before any reading happens:
#   results_due     the company has not reported this quarter yet
#   waiting         results are out, transcript is not
#   ready           transcript downloaded
#   available       a transcript seems to be filed; not downloaded because nobody asked for this quarter yet
#   not_checked     nobody asked for this quarter yet
#   none_published  30+ days since results and every source was checked: no transcript
#   no_results      no results filing found, long after the quarter ended (SME companies report half-yearly)
#   check_failed    a source could not be checked, so we do not know


def _public(doc, info=None, **extra):
    keep = {k: doc[k] for k in ("url", "source", "filed", "matched_by") if doc.get(k)}
    if info:
        keep.update(sha256=info["sha256"], bytes=info["bytes"])
    keep.update(extra)
    return keep


def _try_transcript(doc, recheck=False):
    """Download one candidate. Returns (quarter or None, record)."""
    info = pdfs.download(doc["url"], recheck=recheck)
    pages = pdfs.extract(info["sha256"])["pages"]
    good, why = pdfs.is_transcript(pages)
    if not good:
        return None, _public(doc, info, rejected=why, pages=len(pages))
    filed = date.fromisoformat(doc["filed"][:10]) if doc.get("filed") else None
    called, how = pdfs.call_date(pages, filed)
    named = pdfs.quarter_mentioned(pages)
    quarter = Q.last_ended_before(called) if called else named
    rec = _public(doc, info, pages=len(pages), call_date=called.isoformat() if called else None, call_date_from=how,
                  quarter_named=named, hard_to_read_pages=[p["page"] for p in pages if p["hard_to_read"]])
    if quarter and named and named != quarter:
        rec["warning"] = f"Call date points to {quarter} but the transcript says {named} - please check"
    return quarter, rec


def fetch_stock(stock, n=6, need=None, refresh=False, today=None, log=print):
    """Look at the last n quarters, newest first, and stop once `need` transcripts are in hand (None = get them all)."""
    today = today or date.today()
    ticker = stock["ticker"]
    source = sources.for_stock(stock)
    wanted = source.quarters(n, today)
    old = read_json(documents_path(ticker), {"quarters": {}})["quarters"]
    found, candidates = source.filings(stock, wanted, refresh)
    by_quarter = {q: [] for q in wanted}
    for doc in reversed(candidates):  # newest filing first, so a corrected re-filing wins
        guess = Q.last_ended_before(date.fromisoformat(doc["filed"][:10]))
        if guess in by_quarter:
            by_quarter[guess].append(doc)

    got, notes, problems, examined = {}, {q: [] for q in wanted}, {}, set()
    for quarter in wanted:
        if need and len(got) >= need:
            break
        examined.add(quarter)
        kept = (old.get(quarter) or {}).get("transcript")
        if kept and not any(d["filed"] > (kept.get("filed") or kept.get("seen") or "") for d in by_quarter[quarter]
                            if kept["source"] == "NSE"):
            got[quarter] = kept
            continue
        for doc in by_quarter[quarter]:
            log(f"{quarter}: downloading transcript")
            try:
                actual, rec = _try_transcript(doc)
            except (web.Blocked, web.FetchError) as e:
                problems.setdefault(quarter, []).append(str(e))
                continue
            if actual is None:
                notes[quarter].append(f"NSE filing of {doc['filed'][:10]} is not the transcript itself: {rec.get('rejected')}")
            elif actual in wanted:
                got.setdefault(actual, rec)
                if actual == quarter:
                    break
        old_enough = (today - Q.period_end(quarter)).days > RESULTS_LATE_AFTER_DAYS
        if quarter not in got and (found[quarter]["results"] or old_enough):
            try:
                for doc in source.backup_transcripts(stock, quarter):
                    log(f"{quarter}: trying the backup source")
                    actual, rec = _try_transcript(doc, recheck=True)
                    if actual == quarter:
                        got[quarter] = rec
                        break
            except (web.Blocked, web.FetchError) as e:
                problems.setdefault(quarter, []).append(str(e))
        if quarter not in got and kept:
            got[quarter] = kept

    out = {}
    for quarter in wanted:
        f, before = found[quarter], old.get(quarter) or {}
        entry = {"quarter": quarter, "period_end": Q.period_end(quarter).isoformat(),
                 "result_date": f["results"]["filed"][:10] if f["results"] else None}
        for kind in ("results", "presentation", "press_release"):
            same = (before.get(kind) or {}).get("url") == (f[kind] or {}).get("url")
            entry[kind] = before[kind] if f[kind] and same else _public(f[kind]) if f[kind] else None
        if not entry["press_release"] and entry["results"]:
            if (before.get("press_release") or {}).get("inside_results"):
                entry["press_release"] = before["press_release"]
            elif quarter in got and quarter in examined and "press_checked" not in before:
                log(f"{quarter}: checking the results filing")
                try:
                    info = pdfs.download(entry["results"]["url"])
                    page = pdfs.press_release_page(pdfs.extract(info["sha256"])["pages"])
                    if page:
                        entry["press_release"] = {**entry["results"], "page": page, "inside_results": True}
                    entry["press_checked"] = True
                except (web.Blocked, web.FetchError) as e:
                    notes[quarter].append(f"results filing not opened: {e}")
        if before.get("press_checked"):
            entry["press_checked"] = True
        entry["transcript"] = got.get(quarter) or before.get("transcript")
        notes[quarter] += problems.get(quarter, [])
        ended = (today - Q.period_end(quarter)).days
        if entry["transcript"]:
            status = "ready"
        elif quarter not in examined:
            status = "available" if by_quarter[quarter] else before.get("status") or "not_checked"
        elif problems.get(quarter):
            status = "check_failed"
        elif not entry["result_date"]:
            status = "no_results" if ended > RESULTS_LATE_AFTER_DAYS else "results_due"
        elif (today - date.fromisoformat(entry["result_date"])).days < NONE_PUBLISHED_AFTER_DAYS:
            status = "waiting"
        else:
            status = "none_published"
        entry["status"], entry["notes"] = status, notes[quarter]
        out[quarter] = entry

    record = {"ticker": ticker, "name": stock.get("name", ticker), "market": stock.get("market", "IN"),
              "checked_at": datetime.now().isoformat(timespec="seconds"),
              "quarters": {**old, **out}}  # older quarters stay once found
    write_json(documents_path(ticker), record)
    return record
