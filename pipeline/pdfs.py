"""Download PDFs once, extract text page by page, and judge whether a PDF really is a call transcript."""

import hashlib
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

import pymupdf

from . import web
from .store import CACHE, read_json, write_json

PDF_DIR = CACHE / "pdf"
TEXT_DIR = CACHE / "text"
URLS = CACHE / "urls.json"

# Exchange filings never change once filed. Company websites reuse addresses (SCI's is just "transcript.pdf").
PERMANENT_HOSTS = ("nsearchives.nseindia.in", "nsearchives.nseindia.com", "www.bseindia.com")
RECHECK_SECONDS = 20 * 3600


def download(url, recheck=False):
    """Return {sha256, bytes, fetched_at}. A file we already have is never downloaded again.

    recheck=True asks a company website whether the file behind a reusable address changed.
    """
    urls = read_json(URLS, {})
    known = urls.get(url)
    have = known and (PDF_DIR / f"{known['sha256']}.pdf").exists()
    reusable = urlparse(url).hostname not in PERMANENT_HOSTS
    if have and not (recheck and reusable and time.time() - known["checked"] > RECHECK_SECONDS):
        return known
    headers = {}
    if have:
        if known.get("etag"):
            headers["If-None-Match"] = known["etag"]
        if known.get("modified"):
            headers["If-Modified-Since"] = known["modified"]
    r = web.get(url, headers=headers)
    if have and r.status_code == 304:
        known["checked"] = time.time()
    else:
        body = r.content
        if not body.startswith(b"%PDF"):
            raise web.FetchError(f"Not a PDF: {url}")
        sha = hashlib.sha256(body).hexdigest()
        PDF_DIR.mkdir(parents=True, exist_ok=True)
        path = PDF_DIR / f"{sha}.pdf"
        if not path.exists():
            path.write_bytes(body)
        known = {"sha256": sha, "bytes": len(body), "checked": time.time(),
                 "fetched_at": datetime.now().isoformat(timespec="seconds"),
                 "etag": r.headers.get("ETag"), "modified": r.headers.get("Last-Modified")}
    urls = read_json(URLS, {})
    urls[url] = known
    write_json(URLS, urls)
    return known


def _is_garbled(text):
    """Scanned pages with a bad OCR layer: few of the 'words' are plain words or numbers."""
    tokens = text.split()
    if len(tokens) < 10:
        return True
    good = sum(bool(re.fullmatch(r"[\(\"'“‘]*(?:[A-Za-z][A-Za-z'’\-]*|[₹$]?[\d,./%\-]+)[\)\"'”’.,;:?!%]*", t)) for t in tokens)
    return good / len(tokens) < 0.7


def extract(sha):
    """Page-by-page text, cached. Page numbers are PDF pages, counting from 1."""
    out = TEXT_DIR / f"{sha}.json"
    cached = read_json(out)
    if cached:
        return cached
    with pymupdf.open(PDF_DIR / f"{sha}.pdf") as doc:
        pages = [{"page": i + 1, "text": p.get_text()} for i, p in enumerate(doc)]
    for p in pages:
        p["hard_to_read"] = _is_garbled(p["text"])
    result = {"sha256": sha, "pages": pages}
    write_json(out, result)
    return result


def is_transcript(pages):
    """(True, '') or (False, why). Companies often file just a cover letter that links to the transcript."""
    text = "\n".join(p["text"] for p in pages)
    moderator = len(re.findall(r"\bmoderator\b", text, re.I))
    speakers = Counter(re.findall(r"^\s*([A-Z][A-Za-z.\- ]{2,40}):", text, re.M))
    turns = sum(n for _, n in speakers.items() if n >= 2)
    if len(pages) < 5 or len(text) < 8000:
        return False, f"cover letter or stub ({len(pages)} page(s))"
    if moderator < 2 and turns < 15:
        return False, "no back-and-forth between speakers found"
    return True, ""


def press_release_page(pages):
    """Many companies attach the press release inside the results PDF. Page where it starts, or None.

    Page 1-2 mentions are the cover letter's list of enclosures, and a real heading sits near the top of its page.
    """
    for p in pages[2:]:
        if re.search(r"\b(?:press|media)\s+release\b", p["text"][:600], re.I):
            return p["page"]
    return None


_MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}
_M = "|".join(_MONTHS)
_DATES = re.compile(rf"(?:\b(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m1>{_M}),?\s+(?P<y1>20\d\d)"
                    rf"|\b(?P<m2>{_M})\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y2>20\d\d))", re.I)


def dates_in(text):
    out = []
    for m in _DATES.finditer(re.sub(r"\s+", " ", text)):
        try:
            out.append(date(int(m["y1"] or m["y2"]), _MONTHS[(m["m1"] or m["m2"]).lower()], int(m["d1"] or m["d2"])))
        except ValueError:
            pass
    return out


def call_date(pages, filed=None):
    """(date, how we know). Transcripts print the call date on the title page and usually on every page."""
    def ok(d):
        return filed is None or filed - timedelta(days=45) <= d <= filed

    per_page = Counter(d for p in pages for d in set(dates_in(p["text"])) if ok(d))
    if per_page:
        d, n = per_page.most_common(1)[0]
        if n >= max(3, len(pages) // 2):
            return d, f"printed on {n} of {len(pages)} pages"
    opening = " ".join(p["text"] for p in pages[:5])
    for m in re.finditer(r"(?:conference call|earnings call|concall|con-call|held|organi[sz]ed|conducted)", opening, re.I):
        near = [d for d in dates_in(opening[m.start():m.start() + 250]) if ok(d) and d != filed]
        if near:
            return near[0], "stated near the start"
    early = [d for d in dates_in(opening) if ok(d)]
    if early:
        return min(early), "earliest date near the start (less certain)"
    return None, "no call date found"


def quarter_mentioned(pages):
    """The quarter the opening pages name most, e.g. 'Q2 & H1 FY27' -> Q2FY27. None if never named."""
    opening = " ".join(p["text"] for p in pages[:5])
    found = Counter()
    for m in re.finditer(r"\bQ([1-4])\s*(?:(?:&|and|/)\s*(?:H[12]|9M)\s*)?(?:of\s+)?(?:FY|Financial Year|Fiscal)\s*['’‘]?\s*"
                         r"(?:20)?(\d{2})(?:\s*[-–]\s*(?:20)?(\d{2}))?(?!\d)", opening, re.I):
        found[f"Q{m[1]}FY{m[3] or m[2]}"] += 1
    return found.most_common(1)[0][0] if found else None
