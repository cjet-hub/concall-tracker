"""Concall tracker.

  python tracker.py analyse TICKER [--calls 6]  find and read a company's latest calls (default: 2). Any NSE company
  python tracker.py companies                 refresh the list of all NSE companies
  python tracker.py daily                     check the watchlist, read new calls, email them (for Task Scheduler)
  python tracker.py email TICKER [--send]     preview the email for the latest call, or really send it
  python tracker.py list                      show the watchlist
  python tracker.py add TICKER ["Full name"]  add a stock (NSE symbol)
  python tracker.py remove TICKER             remove a stock (its saved data is kept)
  python tracker.py fetch [TICKER ...]        find and download documents (default: whole watchlist, 6 quarters)
  python tracker.py check [TICKER ...]        look for new documents now
  python tracker.py read [TICKER ...]         read transcripts with Claude Code (--last 2, --quarter Q2FY27, --force)
  python tracker.py status [TICKER ...]       what we have for each quarter (no internet)
"""

import argparse
import sys
from datetime import date, datetime

from pipeline import analyse, companies, fetch, mailer, reader, store, summary, web
from pipeline.quarters import period_end


def pick(tickers):
    stocks = store.watchlist()
    if not tickers:
        return stocks
    found = {t: store.company(t) for t in tickers}
    missing = [t for t, c in found.items() if not c]
    if missing:
        sys.exit(f"Not an NSE company: {', '.join(missing)}. If it listed recently, run: python tracker.py companies")
    return list(found.values())


def cmd_list(a):
    for s in store.watchlist():
        print(f"{s['ticker']:<12} {s.get('name', '')}")


def cmd_add(a):
    t = a.ticker.upper()
    known = store.company(t)
    if not known:
        sys.exit(f"{a.ticker!r} is not in the list of NSE companies")
    stocks = store.watchlist()
    if any(s["ticker"] == t for s in stocks):
        return print(f"{t} is already on the watchlist")
    store.save_watchlist(stocks + [{"ticker": t, "name": a.name or known["name"], "market": a.market}])
    print(f"Added {t}. Next: python tracker.py fetch {t}")


def cmd_remove(a):
    t = a.ticker.upper()
    stocks = store.watchlist()
    left = [s for s in stocks if s["ticker"] != t]
    if len(left) == len(stocks):
        sys.exit(f"{t} is not on the watchlist")
    store.save_watchlist(left)
    print(f"Removed {t}. Its saved data is still in data/{t}")


def show(record):
    print(f"\n{record['ticker']} - {record['name']}   (checked {record['checked_at'].replace('T', ' ')})")
    print(f"  {'Quarter':<8} {'Results':<11} {'Call':<11} {'Transcript':<26} {'Presentation':<13} Press release")
    for q in sorted(record["quarters"], key=period_end, reverse=True):
        e = record["quarters"][q]
        t = e["transcript"]
        tr = f"{e['status']} ({t['source']}, {t['pages']}p)" if t else e["status"]
        pr = e["press_release"]
        press = "-" if not pr else f"in results PDF, p{pr['page']}" if pr.get("inside_results") else pr["filed"][:10]
        deck = e["presentation"]["filed"][:10] if e["presentation"] else "-"
        print(f"  {q:<8} {e['result_date'] or '-':<11} {(t or {}).get('call_date') or '-':<11} {tr:<26} {deck:<13} {press}")
        for note in e["notes"] + ([t["warning"]] if t and t.get("warning") else []):
            print(f"           ! {note}")


def cmd_fetch(a, refresh=False):
    failed = False
    for s in pick(a.tickers):
        try:
            show(fetch.fetch_stock(s, n=a.quarters, refresh=refresh))
        except (web.Blocked, web.FetchError) as e:
            failed = True
            print(f"\n{s['ticker']}: could not check - {e}")
    print(f"\nInternet requests made: {web.request_count()}")
    if failed:
        sys.exit(1)


def cmd_companies(a):
    print(f"{companies.refresh()} companies saved")


def cmd_analyse(a):
    for s in pick(a.tickers):
        try:
            analyse.analyse(s, a.calls)
        except Exception as e:
            sys.exit(f"  {s['ticker']}: FAILED - {e}")


NEW_CALL_DAYS = 30  # older calls are never read or emailed automatically


def cmd_daily(a):
    """New calls only: anything older waits until you click Analyse."""
    print(f"\n=== {datetime.now():%Y-%m-%d %H:%M}")
    failed = False
    for s in store.watchlist():
        t = s["ticker"]
        try:
            record = fetch.fetch_stock(s, need=1, refresh=True, log=lambda text: None)
            got = [q for q, e in record["quarters"].items() if e["transcript"]]
            newest = max(got, key=period_end) if got else None
            when = record["quarters"][newest]["transcript"].get("call_date") if newest else None
            read = {c["quarter"] for c in summary.calls(t)}
            if not when or newest in read or (date.today() - date.fromisoformat(when)).days > NEW_CALL_DAYS:
                top = max(record["quarters"], key=period_end)
                print(f"  {t}: nothing new ({top}: {record['quarters'][top]['status']})")
                if newest not in read:
                    continue
            else:
                analyse.analyse(s, calls=2)
            call = next(c for c in summary.calls(t) if c["quarter"] == newest)
            if not mailer.ready():  # email is optional
                continue
            if (date.today() - date.fromisoformat(call["call_date"])).days <= NEW_CALL_DAYS and mailer.send(call):
                print(f"  {t} {newest}: emailed")  # also catches a call read earlier whose email failed
        except Exception as e:
            failed = True
            print(f"  {t}: FAILED - {e}")
    if failed:
        sys.exit(1)


def cmd_email(a):
    for s in pick([a.ticker]):
        saved = summary.calls(s["ticker"])
        if not saved:
            sys.exit(f"{s['ticker']} has not been analysed yet")
        if a.send:
            mailer.send(saved[-1], force=True)
            return print("Sent")
        subject, html = mailer.build(saved[-1])
        path = store.JOBS / "email-preview.html"
        path.write_text('<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width">' + html, encoding="utf-8")
        print(f"Subject: {subject}\nPreview (nothing was sent): {path}")


def cmd_status(a):
    for s in pick(a.tickers):
        rec = store.read_json(store.documents_path(s["ticker"]))
        show(rec) if rec else print(f"\n{s['ticker']}: nothing fetched yet")


def cmd_read(a):
    """Oldest first: each call is compared with the ones before it."""
    failed = False
    for s in pick(a.tickers):
        t = s["ticker"]
        have = (store.read_json(store.documents_path(t)) or {"quarters": {}})["quarters"]
        todo = sorted((q for q, e in have.items() if e["transcript"]), key=period_end)
        if a.last:
            todo = todo[-a.last:]
        if a.quarter:
            todo = [q for q in todo if q == a.quarter.upper()]
        if not todo:
            print(f"{t}: no transcript to read. Try: python tracker.py fetch {t}")
        for q in todo:
            if a.recheck and not (store.DATA / t / "calls" / f"{q}.json").exists():
                continue
            if not a.recheck and (store.DATA / t / "calls" / f"{q}.json").exists() and not a.force:
                print(f"  {t} {q}: already read (use --force to read it again)")
                continue
            try:
                _, rep, runs = reader.read_call(s, q, recheck=a.recheck)
            except Exception as e:
                failed = True
                print(f"  {t} {q}: FAILED - {e}")
                break  # later calls need this one
            first = rep["first_pass"]
            print(f"  {t} {q}: done in {sum(r['minutes'] for r in runs):.1f} min. Quotes verified: {rep['quotes_verified']} of {rep['quotes']}"
                  + (f" (first try {first['quotes_verified']} of {first['quotes']})" if first else "")
                  + f". Items fully verified: {rep['items_verified']} of {rep['items']}")
            for f in rep["failed"]:
                print(f"      unverified {f['section']}: {f['what'][:80]} - {f['why']}")
    if failed:
        sys.exit(1)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(run=cmd_list)
    x = sub.add_parser("add")
    x.add_argument("ticker")
    x.add_argument("name", nargs="?")
    x.add_argument("--market", default="IN", choices=["IN"])
    x.set_defaults(run=cmd_add)
    x = sub.add_parser("remove")
    x.add_argument("ticker")
    x.set_defaults(run=cmd_remove)
    for name, fn in (("fetch", cmd_fetch), ("check", lambda a: cmd_fetch(a, refresh=True)), ("status", cmd_status)):
        x = sub.add_parser(name)
        x.add_argument("tickers", nargs="*")
        x.add_argument("--quarters", type=int, default=6)
        x.set_defaults(run=fn)
    sub.add_parser("companies").set_defaults(run=cmd_companies)
    x = sub.add_parser("analyse")
    x.add_argument("tickers", nargs="+")
    x.add_argument("--calls", type=int, default=2, choices=range(1, 7))
    x.set_defaults(run=cmd_analyse)
    sub.add_parser("daily").set_defaults(run=cmd_daily)
    x = sub.add_parser("email")
    x.add_argument("ticker")
    x.add_argument("--send", action="store_true")
    x.set_defaults(run=cmd_email)
    x = sub.add_parser("read")
    x.add_argument("tickers", nargs="*")
    x.add_argument("--quarter", help="only this one, e.g. Q2FY27")
    x.add_argument("--last", type=int, help="only the latest N calls")
    x.add_argument("--force", action="store_true", help="read again even if already done")
    x.add_argument("--recheck", action="store_true", help="run the quote checks again on saved output, without using Claude")
    x.set_defaults(run=cmd_read)
    a = p.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
