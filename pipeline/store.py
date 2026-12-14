"""Paths, and safe JSON reading / writing."""

import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"        # public: what the viewer reads
CACHE = ROOT / "cache"      # private: PDFs, full text, raw feeds
JOBS = ROOT / "jobs"        # private: one folder per Claude run, progress files
WATCHLIST = ROOT / "watchlist.json"
COMPANIES = DATA / "companies.json"

TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9&\-]{0,19}$")


def _patiently(action):
    """Windows refuses to replace a file while another program is reading it: wait a moment and try again."""
    for attempt in range(20):
        try:
            return action()
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def read_json(path, default=None):
    path = Path(path)
    try:
        return json.loads(_patiently(lambda: path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return default


def write_json(path, obj, compact=False):
    """Write to a temp file first, so a crash never leaves a half-written file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, indent=None if compact else 2, ensure_ascii=False) + "\n", encoding="utf-8")
    _patiently(lambda: os.replace(tmp, path))


def watchlist():
    return read_json(WATCHLIST, {"stocks": []})["stocks"]


def save_watchlist(stocks):
    write_json(WATCHLIST, {"stocks": stocks})


def companies():
    """Every searchable company: [{ticker, name, market, board}]"""
    return read_json(COMPANIES, {"companies": []})["companies"]


def company(ticker):
    """Look a ticker up in the watchlist, then in the full company list. None if unknown."""
    ticker = ticker.upper()
    listed = next((c for c in companies() if c["ticker"] == ticker), None)
    followed = next((c for c in watchlist() if c["ticker"] == ticker), None)
    return {**(listed or {}), **(followed or {})} or None


def documents_path(ticker):
    return DATA / ticker / "documents.json"
