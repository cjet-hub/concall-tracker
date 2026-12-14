"""One short email per newly read call, through Resend. Inline styles, because mail apps ignore stylesheets."""

import os
from datetime import datetime
from html import escape

import requests

from . import claude_cli  # noqa: F401  (loads .env)
from . import summary
from .store import JOBS, read_json, write_json

SENT = JOBS / "sent.json"
NAMES = {"raised": ("Raised", "#0b6b36"), "cut": ("Cut", "#a3221a"), "quietly_dropped": ("Quietly dropped", "#a3221a"), "replaced": ("Replaced", "#8a5200")}


def _e(x):
    return escape(str(x if x is not None else ""))


def build(call):
    """(subject, html)"""
    src = call["sources"]["transcript"]

    def ref(item):
        ev = (item.get("evidence") or [None])[0]
        link = summary.page_link(src, ev["page"]) if ev else None
        where = f' <a href="{_e(link)}" style="color:#1f5fbf">p{_e(ev["page"])}</a>' if link else ""
        return where + ("" if item.get("verified", True) else ' <b style="color:#8a5200">[unverified]</b>')

    def block(title, rows, empty=None):
        if not rows and not empty:
            return ""
        body = "".join(f'<li style="margin:0 0 9px">{r}</li>' for r in rows) or f'<li style="color:#667085">{empty}</li>'
        return f'<h3 style="font-size:16px;margin:22px 0 8px">{title}</h3><ul style="margin:0;padding-left:18px">{body}</ul>'

    changes = []
    for g in call["guidance"]:
        if g["status"] not in NAMES:
            continue
        name, colour = NAMES[g["status"]]
        before = (g.get("previous") or {}).get("value")
        text = f"{_e(before)} → <b>{_e(g['value'])}</b>" if g.get("value") else f"was {_e(before)}"
        changes.append(f'<b style="color:{colour}">{name}</b> {_e(g["label"])}: {text}{ref(g)}')
    flags = [f"{_e(f['text'])}{ref(f)}" for f in summary.bad_flags(call)]
    text_of = {p["id"]: p["text"] for p in summary.promises(call["ticker"])}
    missed = [f"{_e(text_of.get(u['id'], u['id']))}. {_e(u.get('note'))}{ref(u)}" for u in call["promise_updates"] if u["status"] == "missed"]
    way, _ = summary.direction(call)
    title = f"{call['name']} {call['quarter']}"
    subject = f"{title}: " + (f"guidance {way}" if way else "first call read") + f", {len(flags)} red flag{'' if len(flags) == 1 else 's'}"
    if missed:
        subject += f", {len(missed)} missed promise{'' if len(missed) == 1 else 's'}"
    ok = call["check"]
    html = (f'<div style="font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;font-size:16px;line-height:1.5;color:#1c2430;max-width:600px;margin:0 auto;padding:8px">'
            f'<h2 style="font-size:20px;margin:0">{_e(title)}</h2>'
            f'<div style="color:#667085;font-size:14px">Call on {_e(call["call_date"])}. Tone: {_e(call["tone"]["vs_last"].replace("_", " "))}</div>'
            + block("In 60 seconds", [_e(s["text"]) + ref(s) for s in call["summary"]])
            + block("Guidance changes", changes, "No changes" if call.get("previous_call") else "First call read, so nothing to compare with")
            + block("Red flags", flags, "None") + block("Missed promises", missed)
            + f'<p style="color:#667085;font-size:13px;margin-top:24px">{ok["quotes_verified"]} of {ok["quotes"]} quotes verified word for word. '
              f'Read by Claude; not investment advice.</p></div>')
    return subject, html


def ready():
    return bool(os.environ.get("RESEND_API_KEY") and os.environ.get("EMAIL_TO"))


def send(call, force=False):
    """True if sent now, False if this call was already emailed."""
    key, to = os.environ.get("RESEND_API_KEY"), os.environ.get("EMAIL_TO")
    if not key or not to:
        raise RuntimeError("Email is not set up: copy .env.example to .env and fill in RESEND_API_KEY and EMAIL_TO")
    name, sent = f"{call['ticker']}-{call['quarter']}", read_json(SENT, {})
    if name in sent and not force:
        return False
    subject, html = build(call)
    r = requests.post("https://api.resend.com/emails", timeout=60, headers={"Authorization": f"Bearer {key}"},
                      json={"from": os.environ.get("EMAIL_FROM") or "Concall Tracker <onboarding@resend.dev>", "to": [to],
                            "subject": subject, "html": html})
    if r.status_code >= 300:
        raise RuntimeError(f"Resend error {r.status_code}: {r.text[:300]}")
    sent[name] = datetime.now().isoformat(timespec="seconds")
    write_json(SENT, sent)
    return True
