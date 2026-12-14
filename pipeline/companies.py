"""The searchable list of every company on NSE: main board and SME (Emerge) board, from NSE's own files."""

import csv
import io
from datetime import datetime

from . import web
from .store import COMPANIES, TICKER_RE, write_json

LISTS = {"equities": "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
         "sme": "https://nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv"}


def parse(text, board):
    rows = csv.DictReader(io.StringIO(text))
    out = []
    for row in rows:
        row = {(k or "").strip().upper().replace("_", " "): (v or "").strip() for k, v in row.items() if isinstance(v, str)}
        ticker, name = row.get("SYMBOL", "").upper(), row.get("NAME OF COMPANY", "")
        if TICKER_RE.match(ticker) and name:
            out.append({"ticker": ticker, "name": name, "market": "IN", "board": board})
    return out


def refresh():
    found = {}
    for board, url in LISTS.items():
        rows = parse(web.get(url).content.decode("utf-8-sig", "replace"), board)
        if len(rows) < 100:
            raise web.FetchError(f"NSE's {board} list looks wrong ({len(rows)} companies), keeping the old one")
        for c in rows:
            found.setdefault(c["ticker"], c)  # a company on both boards counts as main board
    write_json(COMPANIES, {"updated": datetime.now().date().isoformat(), "source": "NSE",
                           "companies": sorted(found.values(), key=lambda c: c["ticker"])}, compact=True)
    return len(found)
