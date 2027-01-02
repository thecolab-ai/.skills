#!/usr/bin/env python3
"""Read the two-column product-specific rule tables in the agreement annexes that Customs hosts."""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime

import pdf_text
from runner import SourceError

CODE = r"(?:\d{2}\.\d{2}\.\d{2}|\d{4}\.\d{2}|\d{2}\.\d{2}|\d{4})(?![\d.])"
RANGE = re.compile(rf"(?P<first>{CODE})(?:\s*†?\s*-\s*(?P<last>{CODE}))?(?=$|\s|†|\[\d\])")
DASH = re.compile(r"[\u2010-\u2015\u2212]")
HEAD = re.compile(r"(?i)(section [IVXL]+|chapter \d{1,2})\b\s*(.*)", re.S)
MINIMUM = 60  # a table with fewer rules has not been read whole
NOTE = re.compile(r"(?i)(section|chapter|heading|subheading)\s+note\b")


def raise_marks(glyphs):
    """Turn small raised digits into [n] on the line that they belong to."""
    if not glyphs:
        return glyphs
    size = Counter(round(g[3], 1) for g in glyphs if g[4].strip()).most_common(1)
    size = size[0][0] if size else 0
    big = [g for g in glyphs if g[3] >= size * .8]
    out = list(big)
    for g in glyphs:
        if g[3] < size * .8:
            below = [b[1] for b in big if -1 <= g[1] - b[1] < 9]
            text = f"[{g[4]}]" if g[4].isdigit() else g[4]
            out.append((g[0], max(below, default=g[1]), *g[2:4], text))
    return out


def cell(page, x0, x1, y0, y1):
    part = pdf_text.Page.__new__(pdf_text.Page)
    part.glyphs = raise_marks([g for g in page.glyphs if x0 <= g[0] < x1 and y0 <= g[1] < y1])
    return [text for _, _, text in part.lines()]


def join(lines):
    """One line for each alternative or list item, as the table sets them out."""
    out = ""
    for line in lines:
        new = not out or re.search(r"(;|; or|; and|:|\.)$", out) or re.match(r"(\([a-z]\)|–) ", line)
        out += ("\n" if new and out else "" if out.endswith("-") and re.match("[a-z]", line) else " " if out else "") + line
    return out


def grid(page):
    """Rows as (top, bottom, column edge or None), and the table's left, right and bottom."""
    walls = [b for b in page.boxes if b[2] - b[0] < 1.6 and b[3] - b[1] > 3]
    if not walls:
        return [], None
    left, right = min(b[0] for b in walls), max(b[0] for b in walls)
    edges = []
    for y in sorted((b[1] for b in page.boxes if b[3] - b[1] < 1.6 and b[2] - b[0] > 30 and abs(b[0] - left) < 4), reverse=True):
        if not edges or edges[-1] - y > 3:
            edges.append(y)
    rows = []
    for top, bottom in zip(edges, edges[1:]):
        inner = sorted({round(b[0]) for b in walls if left + 20 < b[0] < right - 20 and b[1] < (top + bottom) / 2 < b[3]})
        if len(inner) > 2 or len(inner) == 2 and inner[1] - inner[0] > 2:
            return [], None  # another kind of table, such as the origin quota appendix
        rows.append((top, bottom, inner[0] if inner else None))
    return rows, (left, right, edges[-1] if edges else 0)


def digits(code):
    return code.replace(".", "")


def bounds(first, last):
    low, high = digits(first), digits(last or first)
    return int(low.ljust(6, "0")), int(high.ljust(6, "9"))


def read(data):
    """All rules as {hs, low, high, parts, page, section, chapter, notes, footnotes}, in table order."""
    document = pdf_text.Document(data)
    rules, section, chapter, notes, heading_marks = [], "", "", [], []
    edition, last = "", None
    for number, meta in enumerate(document.pages(), 1):
        page = pdf_text.Page(document, meta)
        lines = [text for _, _, text in page.lines()]
        edition = edition or next((t for t in lines if re.match(r"(?i)as certified on", t)), "")
        rows, box = grid(page)
        if not rows:
            continue
        foot = [t for t in cell(page, 0, 9999, 50, box[2] - 2)
                if not re.fullmatch(r"(?i)annex [\w-]+ – \d+", t)]
        page_notes, current = {}, None
        for line in foot:
            found = re.match(r"(\[?\d\]?|†)\s*(?=[A-Z])(.*)", line)
            if found:
                current = found[1].strip("[]")
                page_notes[current] = found[2]
            elif current:
                page_notes[current] += ("" if page_notes[current].endswith("-") else " ") + line

        def marked(text):
            marks = dict.fromkeys(a or b for a, b in re.findall(r"\[(\d)\]|(†)", text))
            return [page_notes[m] for m in marks if m in page_notes]

        for top, bottom, edge in rows:
            if edge is None:
                text = join(cell(page, box[0], 9999, bottom, top))
                a, b = "", text
            else:
                a = " ".join(cell(page, box[0], edge, bottom, top))
                b = join(cell(page, edge, 9999, bottom, top))
                text = f"{a}\n{b}".strip()
            if not text or re.search(r"(?i)column 1|HS Classification", a or text) or a.startswith("HS "):
                continue
            head = HEAD.match(text)
            if head:
                if head[1].lower().startswith("section"):
                    section, chapter = " ".join(text.split()), ""
                    notes = []
                    heading_marks = []
                    extra = re.search(r"(?is)section note.*", text)
                    if extra:
                        section, notes = " ".join(text[:extra.start()].split()), [" ".join(extra[0].split())]
                else:
                    extra = re.search(r"(?is)chapter note.*", text)
                    chapter = " ".join((text[:extra.start()] if extra else text).split())
                    notes = [n for n in notes if n.lower().startswith("section")]
                    if extra:
                        notes.append(" ".join(extra[0].split()))
                    heading_marks = marked(text)
                last = "note" if extra and extra[0] else None
            elif edge is None:
                if NOTE.match(text) or last != "note" or not notes:
                    notes = [*notes, text]
                else:
                    notes = [*notes[:-1], notes[-1] + " " + text]
                last = "note"
            else:
                code = RANGE.match(DASH.sub("-", a))
                if code:
                    first, end = code["first"], code["last"]
                    rest = re.sub(r"^(?:\s|†|\[\d\])*", "", a[code.end():])
                    if re.match(r"-?\s*\d{2}[.\d]", DASH.sub("-", rest)):
                        raise SourceError(f"unexpected code text {a!r} on PDF page {number}")
                    low, high = bounds(first, end)
                    if low > high:
                        raise SourceError(f"reversed code range {a!r} on PDF page {number}")
                    rules.append({"hs": first + (f"-{end}" if end else ""), "low": low, "high": high,
                                  "parts": [], "page": number, "section": section, "chapter": chapter,
                                  "notes": notes, "footnotes": list(heading_marks)})
                    if b or rest:
                        rules[-1]["parts"].append({"goods": rest or None, "rule": b})
                elif re.match(r"\d{2}[.\d]", a):
                    raise SourceError(f"unexpected code text {a!r} on PDF page {number}")
                elif not rules:
                    raise SourceError(f"a table row without a code on PDF page {number}: {a[:60]!r}")
                elif a:
                    rules[-1]["parts"].append({"goods": a, "rule": b})
                elif rules[-1]["parts"]:
                    before = rules[-1]["parts"][-1]["rule"]
                    rules[-1]["parts"][-1]["rule"] = join([before, b])
                else:
                    raise SourceError(f"a rule without a code on PDF page {number}")
                rules[-1]["footnotes"] += [n for n in marked(a + b) if n not in rules[-1]["footnotes"]]
                last = "rule"
    broken = [r for r in rules if not r["parts"] or any(not p["rule"] or "\ufffd" in p["rule"] for p in r["parts"])]
    when = re.search(r"(?i)as certified on (\d{1,2} \w+ \d{4})", edition)
    if len(rules) < MINIMUM or not when:
        raise SourceError("the rule table could not be found in the published annex")
    return {"rules": rules, "edition": datetime.strptime(when[1].title(), "%d %B %Y").date().isoformat(), "broken": broken}
