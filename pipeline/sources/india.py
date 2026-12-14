"""India: NSE's announcements feed first, Screener.in only for transcripts NSE does not have."""

import re
import time
from datetime import date, datetime, timedelta
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup

from .. import quarters as Q
from .. import web
from ..store import CACHE, read_json, write_json

NSE_FEED = "https://www.nseindia.com/api/corporate-announcements"
FEED_TTL = 3600          # re-use a feed fetched within the last hour
SCREENER_TTL = 12 * 3600


def quarters(n, today):
    return Q.last_n(n, today)


# --- NSE ---------------------------------------------------------------------------------
def _nse_rows(ticker, since: date, refresh, board="equities"):
    path = CACHE / "nse" / f"{ticker}.json"
    cached = read_json(path)
    if cached and not refresh and cached["since"] <= since.isoformat() and time.time() - cached["ts"] < FEED_TTL:
        return cached["rows"]
    r = web.get(NSE_FEED, headers={"Accept": "application/json", "Referer": "https://www.nseindia.com/"},
                params={"index": board, "symbol": ticker, "from_date": since.strftime("%d-%m-%Y"),
                        "to_date": date.today().strftime("%d-%m-%Y")})
    try:
        rows = r.json()
    except ValueError:
        raise web.FetchError("NSE did not return JSON - the feed may have changed")
    if not isinstance(rows, list):
        raise web.FetchError("NSE's feed has changed shape")
    write_json(path, {"ts": time.time(), "since": since.isoformat(), "rows": rows})
    return rows


def _doc(row):
    """Tidy one feed row. None if it has no PDF on NSE's own archive."""
    url = row.get("attchmntFile") or ""
    host = urlparse(url).hostname or ""
    if not url.lower().endswith(".pdf") or not (host.startswith("nsearchives.nseindia.")):
        return None
    filed = datetime.strptime(row["an_dt"], "%d-%b-%Y %H:%M:%S")
    return {"url": url, "source": "NSE", "filed": filed.isoformat(sep=" "), "type": row.get("desc") or "",
            "text": re.sub(r"\s+", " ", row.get("attchmntText") or "").strip()}


def _day(doc):
    return date.fromisoformat(doc["filed"][:10])


def classify(rows, wanted):
    """Sort feed rows into quarters. Pure function, so it can be tested without the internet."""
    docs = sorted(filter(None, map(_doc, rows)), key=lambda d: d["filed"])
    docs = [d for d in docs if "newspaper" not in d["type"].lower()]
    out = {}
    for quarter in wanted:
        end = Q.period_end(quarter)
        window = [d for d in docs if end < _day(d) <= end + timedelta(days=100)]
        board = [d for d in window if d["type"] == "Outcome of Board Meeting"]
        letters = [d for d in window if re.search(r"share\s?holders?['’]?s?\s+letter", d["text"], re.I)]

        results = [d for d in board if re.search(r"financial results?", d["text"], re.I)
                   and not _other_period(d["text"], end)]
        how = "results filing"
        if not results and letters:  # e.g. Eternal: the filing only says "outcome of board meeting"
            results = [d for d in board if _day(d) == _day(letters[0])]
            how = "board meeting on the day of the shareholder letter"
        if not results:
            results = [d for d in board if (_day(d) - end).days <= 60][:1]
            how = "first board meeting after the quarter (less certain)"
        found = {"results": None, "presentation": None, "press_release": None}
        if results:
            first = results[0]
            found["results"] = {**first, "matched_by": how}
            day = _day(first)
            near = [d for d in window if day - timedelta(days=1) <= _day(d) <= day + timedelta(days=4)]
            decks = [d for d in near if d["type"] == "Investor Presentation"] or [d for d in near if d in letters]
            found["presentation"] = decks[0] if decks else None
            press = [d for d in near if d["type"] == "Press Release" and re.search(
                r"financial results?|submission of press release|\bQ[1-4]\b|quarter", d["text"], re.I)]
            found["press_release"] = press[0] if press else None
        out[quarter] = found

    transcripts = [d for d in docs if re.search("transcript", d["text"] + " " + d["url"].rsplit("/", 1)[-1], re.I)]
    return out, transcripts


def _other_period(text, end):
    """True if the filing names a period end and it is not this quarter's."""
    from ..pdfs import dates_in
    m = re.search(r"(?:period|quarter|year)\s+ended\s+(.{0,40})", text, re.I)
    if not m:
        return False
    named = dates_in(re.sub(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b", lambda x: {
        "Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "Jun": "June", "Jul": "July",
        "Aug": "August", "Sep": "September", "Oct": "October", "Nov": "November", "Dec": "December"}[x[1]], m[1]))
    return bool(named) and named[0] != end


def filings(stock, wanted, refresh=False):
    since = min(Q.period_end(q) for q in wanted) + timedelta(days=1)
    return classify(_nse_rows(stock["ticker"], since, refresh, stock.get("board", "equities")), wanted)


# --- Screener (backup) --------------------------------------------------------------------
def parse_screener(html):
    """[(year, month, transcript url)], newest first. The month is when it was filed, not the quarter."""
    out = []
    for li in BeautifulSoup(html, "lxml").select("#documents .concalls li"):
        when = li.find("div")
        link = next((a for a in li.select("a[href]") if a.get_text(strip=True).lower() == "transcript"), None)
        if not (when and link):
            continue
        try:
            d = datetime.strptime(when.get_text(" ", strip=True), "%b %Y")
        except ValueError:
            continue
        out.append((d.year, d.month, urljoin("https://www.screener.in", link["href"])))
    return out


def backup_transcripts(stock, quarter):
    path = CACHE / "screener" / f"{stock['ticker']}.json"
    cached = read_json(path)
    if not cached or time.time() - cached["ts"] > SCREENER_TTL:
        r = web.get(f"https://www.screener.in/company/{quote(stock['ticker'])}/consolidated/")
        cached = {"ts": time.time(), "links": parse_screener(r.text)}
        write_json(path, cached)
    end = Q.period_end(quarter)
    out = []
    for y, m, url in cached["links"]:
        months_after = (y - end.year) * 12 + m - end.month
        if 1 <= months_after <= 3 and url.startswith("https://"):
            out.append({"url": url, "source": "Screener", "filed": None, "type": "Concall transcript",
                        "text": f"Listed on Screener under {date(y, m, 1):%b %Y}"})
    return out
