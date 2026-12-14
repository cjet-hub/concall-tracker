"""HTML building blocks. Everything shown comes from documents or from Claude, so all of it is escaped."""

from html import escape

from pipeline import quarters as Q
from pipeline.summary import page_link

# light-dark(light, dark) picks by the color-scheme Streamlit sets on the app, so a theme switch needs no rerun
CSS = """<style>
:root{
--text:light-dark(#1a212b,#e4e8ee);--soft:light-dark(#566173,#a5b0bf);--line:light-dark(#dde2e9,#333c48);
--page:light-dark(#ffffff,#14181e);--panel:light-dark(#f4f6f8,#1d232b);--link:light-dark(#1d5fb8,#8fbef8);
--good:light-dark(#0b6336,#86dcab);--good-bg:light-dark(#dcf3e5,#17382a);
--bad:light-dark(#a3221a,#ffaca3);--bad-bg:light-dark(#fce4e2,#4a2322);
--warn:light-dark(#7d4b00,#f2c572);--warn-bg:light-dark(#fcedcf,#41321a);
--info:light-dark(#1f4c9c,#a6c9fb);--info-bg:light-dark(#e1ebfc,#203452);
--calm:light-dark(#465264,#bcc6d3);--calm-bg:light-dark(#e9edf2,#2b333e)}
[data-testid="stMainBlockContainer"]{padding-top:4.75rem;max-width:880px}
h1{font-size:2rem!important;line-height:1.2!important;padding:.2rem 0 .3rem!important;text-wrap:balance}
button[role="tab"] p{font-size:1rem}
[data-testid="stCaptionContainer"]{color:var(--soft)!important;opacity:1!important}

.top{display:flex;justify-content:space-between;align-items:center;gap:12px;color:var(--text)}
.top b{font-size:1.05rem}
.top button{font:inherit;font-size:.9rem;color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:99px;padding:6px 14px;cursor:pointer}
.top button:hover{border-color:var(--link);color:var(--link)}
.top button:focus-visible{outline:2px solid var(--link);outline-offset:2px}

.ct{font-size:1rem;line-height:1.6;color:var(--text)}
.ct p{margin:0 0 10px;max-width:72ch}
.ct h3{font-size:1.2rem;line-height:1.3;margin:30px 0 10px;padding:0;color:var(--text)}
.ct .muted{color:var(--soft);font-size:.9rem}
.ct a{color:var(--link);text-underline-offset:2px}
.ct .pill{display:inline-block;padding:2px 10px;border-radius:99px;font-size:.82rem;line-height:1.5;font-weight:600;white-space:nowrap}
.ct .good{background:var(--good-bg);color:var(--good)}.ct .bad{background:var(--bad-bg);color:var(--bad)}
.ct .warn{background:var(--warn-bg);color:var(--warn)}.ct .info{background:var(--info-bg);color:var(--info)}
.ct .calm{background:var(--calm-bg);color:var(--calm)}
.ct .pills{display:flex;flex-wrap:wrap;gap:6px}

.ct .tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:8px 0 12px}
.ct .tile{background:var(--panel);border-radius:10px;padding:12px 14px}
.ct .tile span{display:block;color:var(--soft);font-size:.86rem;line-height:1.4}
.ct .tile b{display:block;font-size:1.25rem;line-height:1.35}
.ct b.good,.ct b.bad,.ct b.warn,.ct b.calm{background:none}.ct b.calm{color:var(--text)}

.ct ol.brief{list-style:none;counter-reset:n;padding:0;margin:0}
.ct ol.brief>li{counter-increment:n;position:relative;padding:12px 0 12px 38px;border-top:1px solid var(--line);font-size:1.06rem}
.ct ol.brief>li:first-child{border-top:0}
.ct ol.brief>li::before{content:counter(n);position:absolute;left:0;top:13px;width:25px;height:25px;border-radius:50%;background:var(--calm-bg);color:var(--calm);font-size:.82rem;font-weight:600;line-height:25px;text-align:center}

.ct .item{border-top:1px solid var(--line);padding:16px 0}
.ct .item:first-of-type{border-top:0}
.ct .name{display:block;font-size:1.08rem;font-weight:600;line-height:1.4;margin:6px 0 2px}
.ct .move{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 10px;margin:2px 0 4px}
.ct .move .was{color:var(--soft)}.ct .move b{font-size:1.08rem}
.ct .step{margin-top:10px;padding-left:14px;border-left:1px solid var(--line)}

.ct details{margin-top:6px}
.ct summary{cursor:pointer;color:var(--link);font-size:.9rem;padding:3px 0;width:fit-content}
.ct summary:focus-visible,.ct a:focus-visible{outline:2px solid var(--link);outline-offset:2px;border-radius:3px}
.ct details.more>summary{font-size:1rem;font-weight:600}
.ct blockquote{margin:6px 0 8px;padding:12px 16px;background:var(--panel);border-radius:10px;color:var(--text);max-width:75ch}
.ct blockquote .muted{display:block;margin-top:6px}

.ct .scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.ct table{border-collapse:separate;border-spacing:0;font-size:.95rem;min-width:100%;line-height:1.5}
.ct th,.ct td{border:0;border-bottom:1px solid var(--line);padding:11px 12px;text-align:left;vertical-align:top;min-width:125px}
.ct th{font-size:.88rem;color:var(--soft);font-weight:600}
.ct td .pill{margin-bottom:4px}.ct td a{white-space:nowrap}
.ct th:first-child,.ct td:first-child{position:sticky;left:0;background:var(--page);padding-left:0;min-width:130px;max-width:200px;font-weight:600}

/* season rows: the company name is a real button whose click area covers the whole row */
[class*="st-key-row-"]{position:relative;border:1px solid var(--line);border-radius:12px;padding:14px 18px;gap:4px!important}
[class*="st-key-row-"]:hover{border-color:var(--link);background:var(--panel)}
[class*="st-key-row-"]:has(button:focus-visible){outline:2px solid var(--link);outline-offset:2px}
[class*="st-key-row-"] *{position:static!important}
[class*="st-key-row-"] button{padding:0!important;min-height:0!important;outline:0!important;box-shadow:none!important;text-align:left;justify-content:flex-start}
[class*="st-key-row-"] button p{font-size:1.1rem;font-weight:600;color:var(--text)}
[class*="st-key-row-"] button::after{content:"";position:absolute!important;inset:0;border-radius:12px;cursor:pointer}

@media(min-width:800px){[class*="st-key-row-"] .pills{position:absolute!important;right:18px;top:50%;transform:translateY(-50%)}}
@media(max-width:640px){
h1{font-size:1.65rem!important}
.ct .tiles{grid-template-columns:repeat(2,1fr)}
[data-testid="stMainBlockContainer"]{padding-left:1.1rem;padding-right:1.1rem}}
</style>"""

# Fixed text only: nothing from documents or Claude ever goes in here. It sets the choice Streamlit itself saves for its
# own theme menu, then reloads. That storage name can change between versions, which is why requirements.txt pins one.
TOP = """<div class="top"><b>Concall tracker</b><button type="button" id="theme-switch">Switch theme</button></div>
<script>
(() => {
  const button = document.getElementById("theme-switch");
  const dark = () => getComputedStyle(document.querySelector(".stApp")).colorScheme.includes("dark");
  const label = () => { button.textContent = dark() ? "Light mode" : "Dark mode"; };
  label(); setTimeout(label, 600);
  button.onclick = () => {
    localStorage.setItem(`stActiveTheme-${location.pathname}-v2`, JSON.stringify(dark() ? "Light" : "Dark"));
    location.reload();
  };
})();
</script>"""

GUIDANCE = {"new": ("New", "info"), "raised": ("Raised", "good"), "maintained": ("Maintained", "calm"), "cut": ("Cut", "bad"),
            "quietly_dropped": ("Quietly dropped", "bad"), "replaced": ("Replaced", "warn"), "not_repeated": ("Not repeated", "calm"),
            "period_ended": ("Period ended", "calm")}
PROMISE = {"open": ("New", "info"), "delivered": ("Delivered", "good"), "on_track": ("On track", "good"), "delayed": ("Delayed", "warn"),
           "missed": ("Missed", "bad"), "not_mentioned": ("Not mentioned", "calm")}
TONE = {"more_confident": ("More confident", "good"), "same": ("Same", "calm"),
        "more_cautious": ("More cautious", "warn"), "first_call": ("First call read", "calm")}
DIRECTION = {"up": ("▲ Up", "good"), "flat": ("→ Flat", "calm"), "down": ("▼ Down", "bad"), None: ("First call read", "calm")}


def wrap(*html):
    return '<div class="ct">' + "".join(html) + "</div>"


def e(text):
    return escape(str(text if text is not None else ""))


def pill(label, kind):
    return f'<span class="pill {kind}">{e(label)}</span>'


def count(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def tiles(call, direction, flags, missed, tracked):
    """The four things to know first."""
    way, n = direction
    before = call.get("previous_call")
    moved = f"{n['raised']} raised, {n['cut'] + n['quietly_dropped']} cut or dropped" if before else "nothing to compare yet"
    cells = [("Guidance", *DIRECTION[way], moved), ("Tone", *TONE[call["tone"]["vs_last"]], f"against {before}" if before else "nothing to compare yet"),
             ("Red flags", flags, "bad" if flags else "calm", "on this call"),
             ("Missed promises", missed, "bad" if missed else "calm", f"of {tracked} tracked")]
    return '<div class="tiles">' + "".join(f'<div class="tile"><span>{e(a)}</span><b class="{kind}">{e(b)}</b><span>{e(c)}</span></div>'
                                         for a, b, kind, c in cells) + "</div>"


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
        rows.append(f'<blockquote>“{e(ev.get("quote"))}”<span class="muted">{e(ev.get("speaker"))}, {where}{mark}</span></blockquote>')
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
    return '<ol class="brief">' + "".join(f"<li>{e(s['text'])}{unverified(s)}{quotes(s['evidence'], src)}</li>" for s in call["summary"]) + "</ol>"


def guidance_changes(call, sources):
    """What moved against the previous call, most important first."""
    order = ["cut", "quietly_dropped", "raised", "replaced", "maintained", "new", "not_repeated", "period_ended"]
    src, rows, quiet = call["sources"]["transcript"], [], []
    labels = {g["key"]: g["label"] for g in call["guidance"]}
    for g in sorted(call["guidance"], key=lambda g: order.index(g["status"])):
        before, now = g.get("previous") or {}, e(g["value"]) if g.get("value") else ""
        if before.get("value") and now:
            change = f'<span class="was">{e(before["value"])}</span><span>→</span><b>{now}</b>'
        elif before.get("value"):
            change = f'<span class="was">Was {e(before["value"])} in {e(before["quarter"])}</span>'
            if g.get("replaced_by") in labels:
                change += f"<span>→ now see “{e(labels[g['replaced_by']])}”</span>"
        else:
            change = f"<b>{now}</b>"
        note = f'<div class="muted">{e(g["note"])}</div>' if g.get("note") else ""
        old = quotes(before.get("evidence"), sources.get(before.get("quarter")), f"What they said in {before.get('quarter')}")
        box = quiet if call.get("previous_call") and g["status"] in ("new", "not_repeated", "period_ended") else rows
        box.append(f'<div class="item">{pill(*GUIDANCE[g["status"]])} <span class="muted">{e(g["period"])}</span><span class="name">{e(g["label"])}</span>'
                    f'{unverified(g)}<div class="move">{change}</div>{note}{quotes(g["evidence"], src)}{old}{searched(g)}</div>')
    if not rows and not quiet:
        return "<p>No guidance was given on this call.</p>"
    more = f'<details class="item more"><summary>{len(quiet)} more: new targets and ones that simply did not come up</summary>{"".join(quiet)}</details>' if quiet else ""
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
            f'<div class="step"><span class="muted">{e(h["quarter"])}: {e(PROMISE[h["status"]][0])}.</span> {e(h.get("note"))}'
            f'{unverified(h)}{quotes(h.get("evidence"), sources.get(h["quarter"]))}</div>' for h in reversed(p["history"]))
        rows.append(f'<div class="item">{tags}<span class="name">{e(p["text"])}</span>{unverified(p)}<div class="muted">Said in {e(p["made"])}, {due}</div>'
                    f'{quotes(p["evidence"], sources.get(p["made"]), "Original promise")}{steps}</div>')
    return "".join(rows) or "<p>None in this group.</p>"


def questions(call):
    src = call["sources"]["transcript"]
    themes = "".join(f'<div class="item"><span class="name">{e(t["theme"])}</span>{unverified(t)}<div>{e(t["summary"])}</div>{quotes(t["evidence"], src)}</div>'
                     for t in call["qa"]["themes"])
    dodged = "".join(f'<div class="item"><span class="name">{e(d["question"])}</span>{unverified(d)}<div class="muted">Asked by {e(d.get("asked_by"))}</div>'
                     f'<div>{e(d["why"])}</div>{quotes(d["evidence"], src, "Their answer")}</div>' for d in call["qa"]["dodged"])
    return (f"<h3>What analysts pushed on</h3>{themes or '<p>No Q&A themes recorded.</p>'}"
            f"<h3>Dodged or vague answers</h3>{dodged or '<p>None found.</p>'}")


def flags(call):
    src = call["sources"]["transcript"]
    rows = "".join(f'<div class="item">{pill("Positive", "good") if f.get("direction") == "positive" else pill("Red flag", "bad")}<div style="margin-top:6px">'
                   f'{e(f["text"])}{unverified(f)}</div>{quotes(f["evidence"], src)}</div>'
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
