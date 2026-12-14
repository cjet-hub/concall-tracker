"""Checks Claude's output against the transcript. Plain string matching, no AI.

For every item:
  1. each quote must appear word for word on a transcript page (only spacing, line breaks, and the style of
     quote marks and dashes are ignored). A right quote with a wrong page number gets the page corrected.
  2. guidance, promises, tone and key numbers must be in management's words, not an analyst's question
  3. every figure in the item's value must be in its quote
  4. every figure in Claude's own wording must appear somewhere in the transcript (or in the earlier calls)
Anything that fails is kept but marked verified: false, with the reason.

What this cannot prove: that the quote was interpreted correctly.
"""

import re

MIN_QUOTE_CHARS = 15
MAX_QUOTE_WORDS = 70

_SAME = str.maketrans({"‘": "'", "’": "'", "‛": "'", "`": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-",
                       "‑": "-", "−": "-", "‐": "-", "­": None, "​": None, "﻿": None, "₹": "₹"})


def _squash(text, join_hyphens=False):
    """Text without any spacing, plus the position each kept character came from."""
    chars, where = [], []
    i = 0
    while i < len(text):
        if join_hyphens and text[i] == "-":
            m = re.match(r"-[ \t]*\n\s*", text[i:])
            if m:
                i += m.end()
                continue
        c = text[i].translate(_SAME)
        if c and not c.isspace():
            chars.append(c)
            where.extend([i] * len(c))
        i += 1
    return "".join(chars), where


class Transcript:
    def __init__(self, pages, people=()):
        self.pages = pages
        self._squashed = [[_squash(p["text"], j) for j in (False, True)] for p in pages]
        self.numbers = numbers(" ".join(p["text"] for p in pages))
        self._turns = []  # (page index, position, speaker)
        for n, p in enumerate(pages):
            for m in re.finditer(r"^[ \t]*([A-Z][A-Za-z.'’\-]*(?:[ \t]+[A-Z][A-Za-z.'’\-]*){0,4})[ \t]*:[ \t]*$", p["text"], re.M):
                self._turns.append((n, m.start(), m[1].strip()))
        self._drop_headings(people)

    def _drop_headings(self, people):
        """Opening remarks can have section headings ("Lighting:") that look like speakers. A label that is nobody on the
        call is taken as a heading, but only before the Q&A: after that it may be an analyst missing from the list."""
        qa = next(((n, m.start()) for n, p in enumerate(self.pages) for m in [re.search(
            r"first\s+question|(?:begin|start|open)\s+(?:with\s+)?(?:the\s+)?(?:floor\s+for\s+)?(?:the\s+)?(?:question|Q\s*&\s*A)", p["text"], re.I)] if m), None)
        if not qa or not people:
            return
        self._turns = [t for t in self._turns if (t[0], t[1]) > qa or re.search(r"moderator|operator", t[2], re.I)
                       or any(_same_person(t[2], x) for x in people)]

    def find(self, quote, stated_page=None):
        """[(page, position)] of every page the quote is on; the stated page first."""
        needle = _squash(quote)[0]
        hits = []
        if not needle:
            return hits
        for n, versions in enumerate(self._squashed):
            for text, where in versions:
                at = text.find(needle)
                if at >= 0:
                    hits.append((self.pages[n]["page"], where[at]))
                    break
        return sorted(hits, key=lambda h: h[0] != stated_page)

    def speaker_at(self, page, position):
        n = next(i for i, p in enumerate(self.pages) if p["page"] == page)
        before = [t for t in self._turns if (t[0], t[1]) <= (n, position)]
        return before[-1][2] if before else None


_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen twenty".split())}
_WORDS.update(thirty=30, forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90)


def numbers(text):
    """Figures in the text as plain strings: 'INR2,000 crores, 12.50%' -> {'2000', '12.5'}. Quarter names are ignored."""
    text = text.translate(_SAME)
    text = re.sub(r"\b(?:Q[1-4]|H[12]|9M|FY\s*'?\s*\d{2,4}(?:\s*-\s*\d{2,4})?)(?![\w%])", " ", text, flags=re.I)
    out = set()
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        n = n.replace(",", "")
        out.add((n.rstrip("0").rstrip(".") if "." in n else n).lstrip("0") or "0")
    out |= {str(_WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in _WORDS}
    return out


def _same_person(a, b):
    def parts(x):
        return {w for w in re.findall(r"[a-z]+", x.lower()) if len(w) > 2 and w not in ("mrs", "capt", "shri", "smt")}
    return bool(parts(a) & parts(b))


def check_quote(ev, transcript, management=None):
    """Adds verified / page / speaker / check_note to one piece of evidence."""
    quote, stated = str(ev.get("quote", "")), ev.get("page")
    ev["verified"], ev["check_note"] = False, ""
    if len(quote.strip()) < MIN_QUOTE_CHARS:
        ev["check_note"] = "quote is too short to prove anything"
        return ev
    if len(quote.split()) > MAX_QUOTE_WORDS:
        ev["check_note"] = f"quote is longer than {MAX_QUOTE_WORDS} words"
        return ev
    hits = transcript.find(quote, stated)
    if not hits:
        ev["check_note"] = "quote not found in the transcript"
        return ev
    page, position = hits[0]
    if page != stated:
        ev["page"], ev["check_note"] = page, f"page corrected from {stated}"
    said_by = transcript.speaker_at(page, position)
    if said_by:
        ev["speaker"] = said_by
        if management and not any(_same_person(said_by, m) for m in management):
            ev["check_note"] = f"said by {said_by}, who is not management"
            return ev
    ev["verified"] = True
    return ev


def _check_item(item, transcript, known, text_fields, value_field=None, management=None, needs_quote=True):
    evidence = item.get("evidence") or []
    for ev in evidence:
        check_quote(ev, transcript, management)
    why = []
    if needs_quote and not evidence:
        why.append("no quote given")
    why += [ev["check_note"] for ev in evidence if not ev["verified"]]
    if value_field and evidence:
        missing = numbers(str(item.get(value_field) or "")) - numbers(" ".join(str(e.get("quote")) for e in evidence))
        if missing:
            why.append(f"figure not in the quote: {', '.join(sorted(missing))}")
    loose = set().union(*(numbers(str(item.get(f) or "")) for f in text_fields)) - transcript.numbers - known
    if loose:
        why.append(f"figure not in the transcript: {', '.join(sorted(loose))}")
    item["verified"], item["check_note"] = not why, "; ".join(why)


# section -> (fields in Claude's own words, field whose figures must be in the quote, must management have said it)
RULES = {
    "summary": (("text",), None, False),
    "guidance": (("label", "note"), "value", True),
    "guidance_dropped": (("note",), None, True),
    "key_numbers": (("label",), "value", True),
    "new_promises": (("text",), None, True),
    "promise_updates": (("note",), None, True),
    "red_flags": (("text",), None, False),
}


def items(call):
    """Every checkable item as (section name, item)."""
    for name in RULES:
        for x in call.get(name) or []:
            yield name, x
    for x in (call.get("qa") or {}).get("themes") or []:
        yield "qa.themes", x
    for x in (call.get("qa") or {}).get("dodged") or []:
        yield "qa.dodged", x
    if call.get("tone"):
        yield "tone", call["tone"]


def check(call, pages, earlier=None, earlier_pages=()):
    """Checks every item in place and returns a report."""
    people = call.get("participants") or {}
    management = people.get("management") or []
    transcript = Transcript(pages, management + (people.get("analysts") or []))
    known = numbers(str(earlier or "") + " ".join(p["text"] for p in earlier_pages))
    for name, item in items(call):
        if name in RULES:
            fields, value, by_management = RULES[name]
        else:
            fields, value, by_management = {"qa.themes": (("theme", "summary"), None, False),
                                            "qa.dodged": (("question", "why"), None, False),
                                            "tone": (("explanation",), None, True)}[name]
        silent = (name == "promise_updates" and item.get("status") == "not_mentioned"
                  or name == "guidance_dropped" and item.get("status") != "replaced")  # nothing was said, so nothing to quote
        _check_item(item, transcript, known, fields, value, management if by_management else None, needs_quote=not silent)

    failed, per_section, quotes, quotes_ok, pages_fixed = [], {}, 0, 0, 0
    for name, item in items(call):
        s = per_section.setdefault(name, {"items": 0, "verified": 0})
        s["items"] += 1
        s["verified"] += item["verified"]
        if not item["verified"]:
            failed.append({"section": name, "what": str(item.get("label") or item.get("text") or item.get("theme") or item.get("question")
                                                        or item.get("id") or item.get("vs_last"))[:160], "why": item["check_note"],
                           "quotes": [e.get("quote") for e in item.get("evidence") or [] if not e["verified"]]})
        for ev in item.get("evidence") or []:
            quotes += 1
            quotes_ok += ev["verified"]
            pages_fixed += ev["check_note"].startswith("page corrected")
    body = " ".join(p["text"] for p in pages).lower()
    words = {"capex": r"capex|capital expenditure", "debt": r"\bdebt\b|borrowing", "order_book": r"order ?book",
             "order_inflow": r"order inflow|new orders|orders won", "margins": r"margin", "working_capital": r"working capital",
             "revenue_growth": r"revenue growth|growth rate", "launches": r"launch", "utilisation": r"utili[sz]ation"}
    doubtful = [t for t in call.get("not_discussed") or [] if t in words and re.search(words[t], body)]
    return {"quotes": quotes, "quotes_verified": quotes_ok, "pages_corrected": pages_fixed,
            "items": sum(s["items"] for s in per_section.values()), "items_verified": sum(s["verified"] for s in per_section.values()),
            "sections": per_section, "failed": failed, "said_not_discussed_but_word_appears": doubtful}
