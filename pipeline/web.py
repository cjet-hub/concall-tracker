"""The only module that touches the internet. Slow on purpose.

- waits between requests to the same site (also across runs)
- retries only dropped connections and server errors, never a refusal
- if a site refuses (401 / 403 / 429) it is left alone for hours, not hammered
- caps the number of requests per run
"""

import time
from urllib.parse import urlparse

import requests

from .store import CACHE, read_json, write_json

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) concall-tracker/0.1 (personal research)"
MIN_GAP = {"www.screener.in": 10}
DEFAULT_GAP = 4
MAX_REQUESTS_PER_RUN = 150
MAX_BYTES = 80 * 1024 * 1024
COOLDOWN = {429: 2 * 3600, 401: 12 * 3600, 403: 12 * 3600}
STATE_FILE = CACHE / "sites.json"


class Blocked(Exception):
    """The site refused us, or is still in its cool-down period."""


class FetchError(Exception):
    """Network problem or an unexpected answer."""


_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_count = 0


def request_count():
    return _count


def get(url, params=None, headers=None, retries=2):
    global _count
    if urlparse(url).scheme != "https":
        raise FetchError(f"Refusing a non-https address: {url}")
    host = urlparse(url).hostname
    for attempt in range(retries + 1):
        sites = read_json(STATE_FILE, {})
        site = sites.setdefault(host, {})
        if site.get("blocked_until", 0) > time.time():
            hours = (site["blocked_until"] - time.time()) / 3600
            raise Blocked(f"{host} refused us earlier (HTTP {site.get('blocked_code')}); trying again in {hours:.1f} h")
        if _count >= MAX_REQUESTS_PER_RUN:
            raise Blocked(f"Reached the limit of {MAX_REQUESTS_PER_RUN} requests for one run")
        gap = MIN_GAP.get(host, DEFAULT_GAP) * (attempt + 1)
        wait = site.get("last", 0) + gap - time.time()
        if 0 < wait <= gap:
            time.sleep(wait)
        _count += 1
        error = None
        try:
            r = _session.get(url, params=params, headers=headers, timeout=60, stream=True)
            body = b""
            for chunk in r.iter_content(256 * 1024):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise FetchError(f"File is larger than {MAX_BYTES // 1024 // 1024} MB: {url}")
            r._content = body
        except requests.RequestException as e:
            r, error = None, f"{type(e).__name__} from {host}"
        site["last"] = time.time()
        if r is not None and r.status_code in COOLDOWN:
            site["blocked_until"] = time.time() + COOLDOWN[r.status_code]
            site["blocked_code"] = r.status_code
            write_json(STATE_FILE, sites)
            raise Blocked(f"{host} refused the request (HTTP {r.status_code}); leaving it alone for "
                          f"{COOLDOWN[r.status_code] // 3600} h")
        write_json(STATE_FILE, sites)
        if r is not None and r.status_code < 400:
            return r
        if r is not None and r.status_code < 500:
            raise FetchError(f"HTTP {r.status_code} from {host}")
        error = error or f"HTTP {r.status_code} from {host}"
    raise FetchError(f"{error} (tried {retries + 1} times)")
