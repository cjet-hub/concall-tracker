"""The Analyse button. Only used on your own computer: the hosted site never imports this file.

The viewer itself still does no scraping and calls no AI. It starts the pipeline as a separate process and
then just watches the files that process writes.
"""

import os
import subprocess
import sys
import time
from datetime import datetime

from pipeline import analyse, store


def progress(ticker):
    return analyse.progress(ticker)


def start(ticker, calls):
    if not store.company(ticker):  # only known tickers ever reach the command line
        raise ValueError(f"Unknown company: {ticker}")
    now = progress(ticker)
    if now and now["state"] in ("queued", "running"):
        return
    store.write_json(analyse.progress_path(ticker), {  # at once, so the page shows it before the new process is up
        "ticker": ticker, "state": "queued", "message": "Starting", "done": 0, "total": 0, "started": time.time(), "beat": time.time()})
    logs = store.ROOT / "logs"
    logs.mkdir(exist_ok=True)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with open(logs / "analyse.log", "a", encoding="utf-8") as log:
        log.write(f"\n{datetime.now():%Y-%m-%d %H:%M:%S} {ticker} ({calls} calls)\n")
        log.flush()
        subprocess.Popen([sys.executable, "-u", str(store.ROOT / "tracker.py"), "analyse", ticker, "--calls", str(int(calls))],
                         cwd=store.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)


def follow(ticker, on):
    stocks = [s for s in store.watchlist() if s["ticker"] != ticker]
    if on:
        stocks.append(store.company(ticker))
    store.save_watchlist(stocks)
