"""HTML building blocks. Everything shown comes from documents or from Claude, so all of it is escaped."""

from html import escape

from pipeline import quarters as Q
from pipeline.summary import page_link

CSS = """<style>
h1{font-size:1.9rem!important;padding:.3rem 0 .6rem!important}
[data-testid="stMainBlockContainer"]{padding-top:2.6rem}
.ct{font-size:15px;line-height:1.5;color:#1c2430}
.ct h3{font-size:17px;margin:26px 0 8px;padding:0}
.ct .muted{color:#667085;font-size:13px}
.ct .pill{display:inline-block;padding:1px 9px;border-radius:99px;font-size:12.5px;font-weight:600;white-space:nowrap}
.ct .good{background:#dcf5e5;color:#0b6b36}.ct .bad{background:#fde3e1;color:#a3221a}.ct .warn{background:#fdefd2;color:#8a5200}
.ct .info{background:#e0ebfd;color:#1f4fa8}.ct .calm{background:#eceff3;color:#475467}
.ct .item{border-top:1px solid #e6e9ee;padding:11px 0}
.ct .item:first-of-type{border-top:0}
.ct details{margin-top:3px}.ct summary{cursor:pointer;color:#476079;font-size:13px}
.ct blockquote{margin:6px 0;padding:4px 12px;border-left:3px solid #c5cedb;color:#344054;font-size:14px}
.ct a{color:#1f5fbf}
.ct .scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.ct table{border-collapse:collapse;font-size:14px;min-width:100%}
.ct th,.ct td{border-bottom:1px solid #e6e9ee;padding:8px 10px;text-align:left;vertical-align:top;min-width:120px}
.ct th{font-size:12.5px;color:#667085;font-weight:600}
.ct th:first-child,.ct td:first-child{position:sticky;left:0;background:#fff;min-width:135px;max-width:190px;font-weight:600}
.ct ol{padding-left:20px;margin:0}.ct ol li{margin-bottom:9px}
.ct .facts{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;margin:4px 0 2px}
</style>"""

GUIDANCE = {"new": ("New", "info"), "raised": ("Raised", "good"), "maintained": ("Maintained", "calm"), "cut": ("Cut", "bad"),
            "quietly_dropped": ("Quietly dropped", "bad"), "replaced": ("Replaced", "warn"), "not_repeated": ("Not repeated", "calm"),
            "period_ended": ("Period ended", "calm")}
PROMISE = {"open": ("New", "info"), "delivered": ("Delivered", "good"), "on_track": ("On track", "good"), "delayed": ("Delayed", "warn"),
           "missed": ("Missed", "bad"), "not_mentioned": ("Not mentioned", "calm")}
TONE = {"more_confident": ("Tone: more confident", "good"), "same": ("Tone: same", "calm"),
        "more_cautious": ("Tone: more cautious", "warn"), "first_call": ("Tone: first call read", "calm")}
DIRECTION = {"up": ("Guidance ▲ up", "good"), "flat": ("Guidance → flat", "calm"), "down": ("Guidance ▼ down", "bad"),
             None: ("Guidance: nothing to compare yet", "calm")}


def wrap(*html):
    return '<div class="ct">' + "".join(html) + "</div>"


def e(text):
    return escape(str(text if text is not None else ""))


def pill(label, kind):
    return f'<span class="pill {kind}">{e(label)}</span>'


def unverified(item):
    return "" if item.get("verified", True) else f' {pill("⚠ unverified", "warn")} <span class="muted">{e(item.get("check_note"))}</span>'


def quotes(evidence, source, label="Quote"):
    """Each quote with its speaker and a link to the PDF page it is on."""
    if not evidence:
        return ""
    rows = []
    for ev in evidence:
        link = page_link(source, ev.get("page"))
        where = f'<a href="{e(link)}" target="_blank" rel="noopener">page {e(ev.get("page"))} ↗</a>' if link else f'page {e(ev.get("page"))}'
        mark = "" if ev.get("verified") else f' {pill("⚠ unverified", "warn")} {e(ev.get("check_note"))}'
        rows.append(f'<blockquote>“{e(ev.get("quote"))}”<br><span class="muted">{e(ev.get("speaker"))}, {where}{mark}</span></blockquote>')
    pages = ", ".join(dict.fromkeys(f"p{ev.get('page')}" for ev in evidence))
    return f"<details><summary>{e(label)} · {e(pages)}</summary>{''.join(rows)}</details>"


def searched(item):
    """For things not said: show what was looked for instead of a quote."""
    found = item.get("mentions_in_this_call")
    if not found:
        return ""
    words = ", ".join(f"“{e(w)}” {n}×" for w, n in found.items())
    return f'<div class="muted">Searched this transcript for: {words}</div>'


def summary(call):
    src = call["sources"]["transcript"]
    return "<ol>" + "".join(f"<li>{e(s['text'])}{unverified(s)}{quotes(s['evidence'], src)}</li>" for s in call["summary"]) + "</ol>"


def guidance_changes(call, sources):
    """What moved against the previous call, most important first."""
    order = ["cut", "quietly_dropped", "raised", "replaced", "maintained", "new", "not_repeated", "period_ended"]
    src, rows, quiet = call["sources"]["transcript"], [], []
    labels = {g["key"]: g["label"] for g in call["guidance"]}
    for g in sorted(call["guidance"], key=lambda g: order.index(g["status"])):
        before, now = g.get("previous") or {}, e(g["value"]) if g.get("value") else ""
        if before.get("value") and now:
            change = f"{e(before['value'])} → <b>{now}</b>"
        elif before.get("value"):
            change = f"Was {e(before['value'])} ({e(before['quarter'])})"
            if g.get("replaced_by") in labels:
                change += f", now see “{e(labels[g['replaced_by']])}”"
        else:
            change = f"<b>{now}</b>"
        note = f'<div class="muted">{e(g["note"])}</div>' if g.get("note") else ""
        old = quotes(before.get("evidence"), sources.get(before.get("quarter")), f"What they said in {before.get('quarter')}")
        box = quiet if call.get("previous_call") and g["status"] in ("new", "not_repeated", "period_ended") else rows
        box.append(f'<div class="item">{pill(*GUIDANCE[g["status"]])} <b>{e(g["label"])}</b> <span class="muted">{e(g["period"])}</span>'
                    f'{unverified(g)}<div>{change}</div>{note}{quotes(g["evidence"], src)}{old}{searched(g)}</div>')
    if not rows and not quiet:
        return "<p>No guidance was given on this call.</p>"
    more = f'<details class="item"><summary>{len(quiet)} more: new targets and ones that simply did not come up</summary>{"".join(quiet)}</details>' if quiet else ""
    return ("".join(rows) or "<p>No earlier target was changed.</p>") + more


def guidance_table(calls):
    """One row per target, one column per quarter, newest first."""
    keys, newest = {}, list(reversed(calls))
    for c in newest:
        for g in c["guidance"]:
            keys.setdefault(g["key"], g["label"])
    rows = []
    for key, label in keys.items():
        cells = []
        for c in newest:
            g = next((g for g in c["guidance"] if g["key"] == key), None)
            if not g:
                cells.append('<td class="muted">–</td>')
                continue
            ev = (g["evidence"] or [{}])[0]
            link = page_link(c["sources"]["transcript"], ev.get("page")) if ev else None
            ref = f' <a href="{e(link)}" target="_blank" rel="noopener">p{e(ev["page"])} ↗</a>' if link and ev.get("page") else ""
            value = f'<div>{e(g["value"])}</div>' if g.get("value") else ""
            warn = "" if g.get("verified", True) else pill("⚠ unverified", "warn")
            cells.append(f'<td>{pill(*GUIDANCE[g["status"]])}{value}<span class="muted">{e(g["period"])}{ref}</span>{warn}</td>')
        rows.append(f"<tr><td>{e(label)}</td>{''.join(cells)}</tr>")
    head = "".join(f"<th>{e(c['quarter'])}</th>" for c in newest)
    return f'<div class="scroll"><table><tr><th>Target</th>{head}</tr>{"".join(rows)}</table></div>'


def promise_list(promises, sources):
    rows = []
    for p in promises:
        tags = pill(*PROMISE[p["status"]]) + (" " + pill("Overdue", "bad") if p.get("overdue") else "")
        due = f"due {e(p['due_quarter'])}" if p.get("due_quarter") else f"due: {e(p['due_text'])}" if p.get("due_text") else "no date given"
        steps = "".join(
            f'<div style="margin-top:6px"><span class="muted">{e(h["quarter"])}: {e(PROMISE[h["status"]][0])}.</span> {e(h.get("note"))}'
            f'{unverified(h)}{quotes(h.get("evidence"), sources.get(h["quarter"]))}</div>' for h in reversed(p["history"]))
        rows.append(f'<div class="item">{tags} {e(p["text"])}{unverified(p)}<div class="muted">Said in {e(p["made"])}, {due}</div>'
                    f'{quotes(p["evidence"], sources.get(p["made"]), "Original promise")}{steps}</div>')
    return "".join(rows) or "<p>None in this group.</p>"


def questions(call):
    src = call["sources"]["transcript"]
    themes = "".join(f'<div class="item"><b>{e(t["theme"])}</b>{unverified(t)}<div>{e(t["summary"])}</div>{quotes(t["evidence"], src)}</div>'
                     for t in call["qa"]["themes"])
    dodged = "".join(f'<div class="item"><b>{e(d["question"])}</b>{unverified(d)}<div class="muted">Asked by {e(d.get("asked_by"))}</div>'
                     f'<div>{e(d["why"])}</div>{quotes(d["evidence"], src, "Their answer")}</div>' for d in call["qa"]["dodged"])
    return (f"<h3>What analysts pushed on</h3>{themes or '<p>No Q&A themes recorded.</p>'}"
            f"<h3>Dodged or vague answers</h3>{dodged or '<p>None found.</p>'}")


def flags(call):
    src = call["sources"]["transcript"]
    rows = "".join(f'<div class="item">{pill("Positive", "good") if f.get("direction") == "positive" else pill("Red flag", "bad")} '
                   f'{e(f["text"])}{unverified(f)}{quotes(f["evidence"], src)}</div>'
                   for f in sorted(call["red_flags"], key=lambda f: f.get("direction") == "positive"))
    return rows or "<p>Nothing new and material on this call.</p>"


def tone(call):
    t = call["tone"]
    return f'<p>{pill(*TONE[t["vs_last"]])}{unverified(t)}</p><p>{e(t.get("explanation"))}</p>{quotes(t["evidence"], call["sources"]["transcript"], "Lines that show it")}'


def numbers(call):
    src = call["sources"]["transcript"]
    rows = []
    for k in call["key_numbers"]:
        ev = (k["evidence"] or [{}])[0]
        link = page_link(src, ev.get("page"))
        ref = f'<a href="{e(link)}" target="_blank" rel="noopener" title="{e(ev.get("quote"))}">p{e(ev["page"])} ↗</a>' if link and ev.get("page") else ""
        rows.append(f"<tr><td>{e(k['label'])}</td><td>{e(k['value'])}{unverified(k)}</td><td>{e(k.get('period'))}</td><td>{ref}</td></tr>")
    missing = ", ".join(t.replace("_", " ") for t in call["not_discussed"])
    gone = f'<p class="muted">Not discussed on this call: {e(missing)}</p>' if missing else ""
    return f'<div class="scroll"><table><tr><th>Number</th><th>Value</th><th>Period</th><th>Quote</th></tr>{"".join(rows)}</table></div>{gone}'


def links(call):
    names = {"transcript": "Transcript", "presentation": "Presentation", "press_release": "Press release", "results": "Results filing"}
    out = [f'<a href="{e(page_link(call["sources"].get(k)))}" target="_blank" rel="noopener">{n} ↗</a>'
           for k, n in names.items() if page_link(call["sources"].get(k))]
    return f'<div class="muted">{" · ".join(out)}</div>'


def newest_first(quarters):
    return sorted(quarters, key=Q.period_end, reverse=True)
