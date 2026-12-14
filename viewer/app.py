"""Concall tracker viewer.   Start it with start-tracker.bat

Reads the JSON files in data/ and nothing else. On your own computer (CONCALL_LOCAL=1) it also shows an Analyse
button, which starts the pipeline as a separate process. The hosted site has no such button.
"""

import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import quarters as Q  # noqa: E402
from pipeline import store, summary  # noqa: E402
from viewer import parts  # noqa: E402

LOCAL = os.environ.get("CONCALL_LOCAL") == "1"
if LOCAL:
    from viewer import launch

st.set_page_config(page_title="Concall tracker", page_icon="📞", layout="centered")
st.html(parts.CSS)
st.html(parts.TOP, unsafe_allow_javascript=True)  # fixed text, see parts.TOP


def analysed():
    return sorted(p.parent.name for p in store.DATA.glob("*/calls") if any(p.glob("Q*.json")))


@st.cache_data(ttl=600)
def names():
    out = {c["ticker"]: c["name"] for c in store.companies()}
    out.update({c["ticker"]: c["name"] for c in store.watchlist()})
    return {t: re.sub(r"\s+(Limited|Ltd\.?)$", "", n, flags=re.I) for t, n in out.items()}


def show(html):
    st.html(parts.wrap(html))


def open_company(ticker):
    st.query_params["c"] = ticker


def search():
    """Everything on NSE at home; on the hosted site only what has been analysed."""
    known, done = names(), analysed()
    options = done + [t for t in known if t not in done] if LOCAL else done
    st.session_state.setdefault("pick", None)

    def chosen():
        if st.session_state.pick:
            open_company(st.session_state.pick)
            st.session_state.pick = None
    st.selectbox("Search a company", options, key="pick", on_change=chosen, index=None, label_visibility="collapsed",
                 placeholder=f"Search {len(options):,} {'NSE companies' if LOCAL else 'analysed companies'} by name or ticker",
                 format_func=lambda t: f"{known.get(t, t)} ({t})" + (" ✓" if LOCAL and t in done else ""))


# --- results season ------------------------------------------------------------------------
STATUS = {"results_due": "Results due", "waiting": "Waiting", "ready": "Ready to read", "available": "Ready to read",
          "none_published": "No transcript published", "no_results": "No results found", "check_failed": "Could not check", "not_checked": "Not checked"}


def season_row(ticker, quarter):
    entry = ((store.read_json(store.documents_path(ticker)) or {}).get("quarters") or {}).get(quarter) or {}
    call = next((c for c in summary.calls(ticker) if c["quarter"] == quarter), None)
    status = STATUS.get(entry.get("status"), "Not checked")
    if LOCAL:
        p = launch.progress(ticker)
        if p and p["state"] in ("queued", "running"):
            status = "Processing"
    return {"ticker": ticker, "results": entry.get("result_date") or (call or {}).get("result_date") or "", "status": status,
            "way": summary.direction(call)[0] if call else None, "read": bool(call),
            "flags": len(summary.bad_flags(call)) if call else -1, "missed": len(summary.missed(ticker)) if call else -1}


SORTS = {"Latest results": lambda r: r["results"], "Guidance up first": lambda r: {"up": 3, "flat": 2, "down": 1}.get(r["way"], 0),
         "Guidance down first": lambda r: {"down": 3, "flat": 2, "up": 1}.get(r["way"], 0),
         "Most red flags": lambda r: r["flags"], "Most missed promises": lambda r: r["missed"]}


def season():
    st.title("Results season")
    known, followed = names(), [s["ticker"] for s in store.watchlist()]
    row = st.container(horizontal=True, vertical_alignment="bottom")
    quarter = row.selectbox("Quarter", Q.last_n(6, date.today()), width=118)
    order = row.selectbox("Sort by", list(SORTS) + ["Name"], width=202)
    which = row.segmented_control("Companies", ["Watchlist", "All analysed"], default="Watchlist") or "Watchlist"
    rows = [season_row(t, quarter) for t in (followed if which == "Watchlist" else analysed())]
    if not rows:
        return st.info("Nothing here yet.")
    rows.sort(key=lambda r: known.get(r["ticker"], r["ticker"]).lower())
    if order in SORTS:
        rows.sort(key=SORTS[order], reverse=True)
    st.caption(f"{sum(r['read'] for r in rows)} of {len(rows)} calls read for {quarter}")
    for r in rows:
        with st.container(key=f"row-{r['ticker']}"):
            st.button(known.get(r["ticker"], r["ticker"]), key=f"open-{r['ticker']}", type="tertiary", on_click=open_company, args=(r["ticker"],))
            when = f"results {date.fromisoformat(r['results']):%d %b %Y}" if r["results"] else "no results date"
            if r["read"]:
                label, kind = parts.DIRECTION[r["way"]]
                tags = [("Guidance " + label if r["way"] else label, kind), (parts.count(r["flags"], "red flag"), "bad" if r["flags"] else "calm"),
                        (parts.count(r["missed"], "missed promise"), "bad" if r["missed"] else "calm")]
                if r["status"] == "Processing":
                    tags.insert(0, ("Processing", "info"))
            else:
                tags = [(r["status"], "info" if r["status"] in ("Ready to read", "Processing") else "warn" if r["status"] == "Waiting" else "calm")]
            show(f'<div class="muted">{parts.e(r["ticker"])}, {when}</div><div class="pills" style="margin-top:6px">{"".join(parts.pill(*x) for x in tags)}</div>')
    st.caption("Guidance counts targets raised against targets cut or quietly dropped. Waiting means results are out but the transcript "
               "is not. Ready to read means the transcript is there but has not been analysed.")


# --- company --------------------------------------------------------------------------------
@st.fragment(run_every=3)
def progress_box(ticker):
    p = launch.progress(ticker)
    if not p or p["state"] not in ("queued", "running"):
        st.rerun()  # finished: redraw the whole page with the new results
    st.progress(p["done"] / p["total"] if p["total"] else 0.0, text=p["message"])
    st.caption("You can close this page or look at other companies. The work carries on.")


def controls(ticker, saved):
    p = launch.progress(ticker)
    if p and p["state"] in ("queued", "running"):
        return progress_box(ticker)
    if p and p["state"] == "failed":
        st.error(p["message"])
    elif p and not saved:
        st.info(p["message"])
    elif p and p["state"] == "done":
        st.caption(f"Last check, {datetime.fromtimestamp(p['beat']):%d %b %H:%M}: {p['message']}")
    stale = any(summary.is_stale(c, saved) for c in saved)
    followed = any(s["ticker"] == ticker for s in store.watchlist())
    row = st.container(horizontal=True)
    if row.button("Check for new calls" if saved else "Analyse latest 2 calls", type="secondary" if saved else "primary",
                help=None if saved else "About 5 minutes. Uses your Claude plan."):
        launch.start(ticker, 2)
        st.rerun()
    if saved and (len(saved) < 6 or stale) and row.button("Go deeper (6 quarters)",
                                                         help="About 2 minutes per call. Later calls are re-read so they compare with the older ones."):
        launch.start(ticker, 6)
        st.rerun()
    if row.button("Unfollow" if followed else "Follow", help="Followed companies are on the Results season page and are checked daily."):
        launch.follow(ticker, not followed)
        names.clear()
        st.rerun()


def company(ticker):
    known = names()
    if ticker not in known and ticker not in analysed():
        return st.warning("That company is not in the list.")
    st.title(known.get(ticker, ticker))
    saved = summary.calls(ticker)
    if LOCAL:
        controls(ticker, saved)
    if not saved:
        if not (LOCAL and launch.progress(ticker)):
            st.info("This company has not been analysed yet.")
        return
    by_quarter = {c["quarter"]: c for c in saved}
    quarter = saved[-1]["quarter"]
    if len(saved) > 1:
        quarter = st.segmented_control("Call", parts.newest_first(by_quarter), default=quarter, label_visibility="collapsed") or quarter
    call = by_quarter[quarter]
    sources = {q: c["sources"]["transcript"] for q, c in by_quarter.items()}
    promises = summary.promises(ticker)
    ok = call["check"]
    good = ok["quotes"] == ok["quotes_verified"]
    against = f", compared with {call['previous_call']}" if call.get("previous_call") else ""
    show(f'<div class="muted">{parts.e(ticker)} {parts.e(quarter)} call on {date.fromisoformat(call["call_date"]):%d %b %Y}{parts.e(against)}</div>'
         + parts.tiles(call, summary.direction(call), len(summary.bad_flags(call)), len(summary.missed(ticker)), len(promises))
         + f'<div class="pills">{parts.pill(str(ok["quotes_verified"]) + " of " + str(ok["quotes"]) + " quotes verified", "good" if good else "warn")}'
         f'{parts.links(call)}</div>')
    if summary.is_stale(call, saved):
        st.warning("Older calls were read after this one, so its comparisons are out of date."
                   + (" “Go deeper” will finish the update." if LOCAL else ""))
    show("<h3>In 60 seconds</h3>" + parts.summary(call))
    tabs = st.tabs(["Guidance", f"Promises ({len(promises)})", "Q&A", f"Red flags ({len(summary.bad_flags(call))})", "Tone", "Numbers"])
    with tabs[0]:
        show(parts.guidance_changes(call, sources))
        if len(saved) > 1:
            show("<h3>Across quarters</h3>" + parts.guidance_table(saved))
    with tabs[1]:
        groups = {"All": None, "Missed": ("missed",), "Delayed": ("delayed",), "On track": ("on_track",), "Delivered": ("delivered",),
                  "No news": ("open", "not_mentioned")}
        g = groups[st.segmented_control("Status", list(groups), default="All", label_visibility="collapsed", key=f"g-{ticker}") or "All"]
        rank = ["missed", "delayed", "not_mentioned", "on_track", "open", "delivered"]
        shown = sorted((p for p in promises if not g or p["status"] in g), key=lambda p: (not p.get("overdue"), rank.index(p["status"])))
        st.caption(f"Status as of the latest call read ({saved[-1]['quarter']}). “Overdue” means the date has passed without an update.")
        show(parts.promise_list(shown, sources))
    for tab, html in zip(tabs[2:], (parts.questions, parts.flags, parts.tone, parts.numbers)):
        with tab:
            show(html(call))
    st.caption("Read by Claude from the public transcript. “Verified” means the quote is word for word in the transcript; it does not "
               "guarantee the interpretation. Not investment advice.")


search()
current = st.query_params.get("c")
if current:
    if st.button("← Results season", type="tertiary"):
        st.query_params.clear()
        st.rerun()
    company(current.upper())
else:
    season()
