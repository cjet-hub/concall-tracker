"""On demand: find a company's latest calls, read the ones not read yet, oldest first.

Runs as its own process (python tracker.py analyse TICKER), so closing the browser does not stop it.
Progress is written to jobs/_progress/<TICKER>.json for the viewer to show.
"""

import contextlib
import os
import threading
import time

from . import fetch, reader, summary, web
from . import quarters as Q
from .store import JOBS, read_json, write_json

PROGRESS = JOBS / "_progress"
LOCK = JOBS / "reader.lock"
BEAT_SECONDS = 10


def progress_path(ticker):
    return PROGRESS / f"{ticker}.json"


def progress(ticker):
    """What the viewer shows. A run that stopped without saying so (PC shut down) is reported as interrupted."""
    p = read_json(progress_path(ticker))
    if p and p["state"] in ("queued", "running") and time.time() - p["beat"] > 6 * BEAT_SECONDS:
        p.update(state="failed", message="It was interrupted. Start it again: finished calls are kept.")
    return p


class Progress:
    def __init__(self, ticker):
        self.path, self.guard, self.stopped = progress_path(ticker), threading.Event(), False
        self.lock = threading.Lock()
        self.p = {"ticker": ticker, "state": "queued", "message": "Waiting for another company to finish", "done": 0, "total": 0,
                  "started": time.time()}
        self.update()
        threading.Thread(target=self._beat, daemon=True).start()

    def _beat(self):
        while not self.guard.wait(BEAT_SECONDS):
            self.update()

    def update(self, **kw):
        with self.lock:
            if self.stopped:
                return
            self.p.update(kw, beat=time.time())
            write_json(self.path, self.p)
            self.stopped = self.p["state"] in ("done", "failed")
        if self.stopped:
            self.guard.set()


@contextlib.contextmanager
def one_at_a_time():
    """Only one company is read at a time. Windows frees the lock by itself if the process dies."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a+b") as f:
        while True:
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(2)
        try:
            yield
        finally:
            if os.name == "nt":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def _plain(e):
    """An error message a person can act on."""
    text = str(e)
    if "usage limit" in text.lower() or "limit reached" in text.lower() or "hit your" in text.lower():
        return "Your Claude usage limit was reached. Finished calls are kept; start it again after the limit resets."
    if "not logged in" in text.lower() or "/login" in text:
        return "Claude Code is not logged in. Open a terminal, run claude, sign in, then start it again."
    return text[:400]


def analyse(stock, calls=2, log=print):
    """Returns the quarters that were newly read."""
    ticker = stock["ticker"]
    bar = Progress(ticker)
    try:
        with one_at_a_time():
            def say(text, **kw):
                log(f"  {ticker}: {text}")
                bar.update(state="running", message=text, **kw)
            say("Looking for call transcripts")
            record = fetch.fetch_stock(stock, need=calls, log=say)
            have = sorted((q for q, e in record["quarters"].items() if e["transcript"]), key=Q.period_end)[-calls:]
            if not have:
                unsure = any(e["status"] == "check_failed" for e in record["quarters"].values())
                bar.update(state="failed" if unsure else "done", message=(
                    "A source could not be checked, so transcripts may exist. Try again later." if unsure else
                    "No call transcripts found for the last 6 quarters. Many companies don't hold calls or don't publish them."))
                log(f"  {ticker}: {bar.p['message']}")
                return []
            new = []
            for i, q in enumerate(have):
                saved = summary.calls(ticker)
                mine = next((c for c in saved if c["quarter"] == q), None)
                if not mine or summary.is_stale(mine, saved):
                    say(f"Claude is reading the {q} call ({i + 1} of {len(have)}), about 2 minutes", done=i, total=len(have))
                    _, report, _ = reader.read_call(stock, q, log=lambda text: None)
                    log(f"  {ticker} {q}: {report['quotes_verified']} of {report['quotes']} quotes verified, "
                        f"{report['items_verified']} of {report['items']} items fully verified")
                    new.append(q)
                bar.update(done=i + 1, total=len(have))
            bar.update(state="done", message=f"Read {len(new)} call(s)" if new else "Already up to date")
            return new
    except (Exception, KeyboardInterrupt) as e:
        bar.update(state="failed", message=_plain(e) or type(e).__name__)
        raise
