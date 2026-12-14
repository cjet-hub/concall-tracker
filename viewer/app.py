"""Concall tracker viewer.   Start it with start-tracker.bat

Reads the JSON files in data/ and nothing else. On your own computer (CONCALL_LOCAL=1) it also shows an Analyse
button, which starts the pipeline as a separate process. The hosted site has no such button.
"""

import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd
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
          "none_published": "No transcript", "no_results": "No results found", "check_failed": "Could not check", "not_checked": "Not checked"}


def season_row(ticker, quarter, known):
    entry = ((store.read_json(store.documents_path(ticker)) or {}).get("quarters") or {}).get(quarter) or {}
    saved = summary.calls(ticker)
    call = next((c for c in saved if c["quarter"] == quarter), None)
    status, way = STATUS.get(entry.get("status"), "Not checked"), "–"
    if call:
        status = "Done"
        way = {"up": "▲ Up", "flat": "→ Flat", "down": "▼ Down", None: "–"}[summary.direction(call)[0]]
    if LOCAL:
        p = launch.progress(ticker)
        if p and p["state"] in ("queued", "running"):
            status = "Processing"
    result = entry.get("result_date") or (call or {}).get("result_date")
    return {"Ticker": ticker, "Company": known.get(ticker, ticker), "Results": date.fromisoformat(result) if result else None,
            "Transcript": status, "Guidance": way, "Flags": len(summary.bad_flags(call)) if call else None,
            "Missed": len(summary.missed(ticker)) if call else None}


def season():
    st.title("Results season")
    known, followed = names(), [s["ticker"] for s in store.watchlist()]
    a, b = st.columns([1, 2], vertical_alignment="bottom")
    quarter = a.selectbox("Quarter", Q.last_n(6, date.today()))
    which = b.segmented_control("Companies", ["Watchlist", "All analysed"], default="Watchlist") or "Watchlist"
    tickers = followed if which == "Watchlist" else analysed()
    if not tickers:
        return st.info("Nothing here yet.")
    table = pd.DataFrame([season_row(t, quarter, known) for t in tickers])
    for col in ("Flags", "Missed"):
        table[col] = table[col].astype("Int64")
    table["Results"] = pd.to_datetime(table["Results"])
    colour = {"▲ Up": "color:#0b6b36;font-weight:600", "▼ Down": "color:#a3221a;font-weight:600"}
    picked = st.dataframe(table.style.map(lambda v: colour.get(v, ""), subset=["Guidance"]), hide_index=True, width="stretch",
                          on_select="rerun", selection_mode="single-row", key=f"season-{quarter}-{which}",
                          column_order=["Ticker", "Guidance", "Flags", "Missed", "Transcript", "Results", "Company"],
                          column_config={"Results": st.column_config.DateColumn(format="D MMM YY"),
                                         "Flags": st.column_config.NumberColumn(help="Red flags on this call"),
                                         "Missed": st.column_config.NumberColumn(help="Promises management has missed"),
                                         "Ticker": st.column_config.TextColumn(pinned=True)})
    st.caption("Tap a column heading to sort. Tick a row to open the company. Guidance: targets raised against targets cut or "
               "quietly dropped. Flags: red flags on the call. Missed: promises management has missed. Waiting: results are out, the transcript is not.")
    if picked.selection.rows:
        open_company(table.iloc[picked.selection.rows[0]]["Ticker"])
        st.rerun()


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
    a, b, c = st.columns(3)
    if a.button("Check for new calls" if saved else "Analyse latest 2 calls", type="secondary" if saved else "primary", width="stretch",
                help=None if saved else "About 5 minutes. Uses your Claude plan."):
        launch.start(ticker, 2)
        st.rerun()
    if saved and (len(saved) < 6 or stale) and b.button("Go deeper (6 quarters)", width="stretch",
                                                       help="About 2 minutes per call. Later calls are re-read so they compare with the older ones."):
        launch.start(ticker, 6)
        st.rerun()
    if c.button("Unfollow" if followed else "Follow", width="stretch", help="Followed companies are on the Results season page and are checked daily."):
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
        if not LOCAL:
            st.info("This company has not been analysed yet.")
        return
    by_quarter = {c["quarter"]: c for c in saved}
    quarter = saved[-1]["quarter"]
    if len(saved) > 1:
        quarter = st.segmented_control("Call", parts.newest_first(by_quarter), default=quarter, label_visibility="collapsed") or quarter
    call = by_quarter[quarter]
    sources = {q: c["sources"]["transcript"] for q, c in by_quarter.items()}
    way, n = summary.direction(call)
    ok = call["check"]
    good = ok["quotes"] == ok["quotes_verified"]
    against = f", compared with {call['previous_call']}" if call.get("previous_call") else ""
    show(f'<div class="facts">{parts.pill(*parts.DIRECTION[way])}{parts.pill(*parts.TONE[call["tone"]["vs_last"]])}'
         f'{parts.pill(str(ok["quotes_verified"]) + " of " + str(ok["quotes"]) + " quotes verified", "calm" if good else "warn")}</div>'
         f'<div class="muted">{parts.e(ticker)} {parts.e(quarter)} call on {date.fromisoformat(call["call_date"]):%d %b %Y}{parts.e(against)}</div>'
         f'{parts.links(call)}')
    if summary.is_stale(call, saved):
        st.warning("Older calls were read after this one, so its comparisons are out of date."
                   + (" “Go deeper” will finish the update." if LOCAL else ""))
    show("<h3>In 60 seconds</h3>" + parts.summary(call))
    promises = summary.promises(ticker)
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
