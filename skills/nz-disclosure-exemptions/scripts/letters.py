#!/usr/bin/env python3
"""Turn a Commerce Commission exemption letter into numbered paragraphs.

Address blocks, signatures and "please contact ..." paragraphs are left out, and
email addresses and phone numbers are masked, so no personal contact details leave here.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime

from pdf_text import read_pdf

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? ({MONTHS}|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec),? (\d{{4}})\b", re.I)
SALUTATION = re.compile(r"^(tēnā (koe|koutou|kōrua)|kia ora|dear)\b", re.I)
SIGN_OFF = re.compile(r"^(yours (sincerely|faithfully)|nāku|nā māua|ngā mihi|(kind|best) regards|heoi anō)\b", re.I)
NUMBER = re.compile(r"^(A?\d{1,2})(?:\.\s*(?:\|\s*)?|\s*\|\s*)(?=\D)|^(A\d{1,2})\s+(?=\S)")
SUB_ITEM = re.compile(r"^(A?\d{1,2}(?:\.\d{1,2}){1,2}\.?|[a-z]{1,4}\.|\((?:[a-z]{1,2}|[ivx]+|[A-Z]|\d{1,2})\)|[•▪–o])\s")
LIST_GOES_ON = re.compile(r"[;:]( and| or)?$")
MARKERS = re.compile(r"^[\d,\s]+$")
FILE_NUMBER = re.compile(r"^(\d{5,}([.\-v]\d+)*|page \d+( of \d+)?|\d{1,3})$", re.I)
EMAIL = re.compile(r"[\w.+'’-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\d.])(?:\+?64[ -]?(?:\d{1,2}[ -]?)?|\(?0\d{1,2}\)?[ -]?)\d{3}[ -]?\d{3,4}(?:[ -]\d{2,4})?(?!\d|\.\d)")
CONTACT = re.compile(r"\bplease contact\b|\bcontact me\b|\bemail only\b|\be-mail only\b", re.I)


def dates_in(text: str) -> list[str]:
    """Every full date in the text, in order, as ISO dates."""
    found = []
    for day, month, year in DATE.findall(text):
        try:
            found.append(datetime.strptime(f"{day} {month[:3]} {year}", "%d %b %Y").date().isoformat())
        except ValueError:
            continue
    return list(dict.fromkeys(found))


def mask(text: str) -> str:
    return PHONE.sub("[phone number left out]", EMAIL.sub("[email address left out]", text))


def body_size(pages: list[dict]) -> float:
    sizes: Counter = Counter()
    for page in pages:
        for row in page["rows"]:
            sizes[round(row["size"], 1)] += len(row["text"])
    return sizes.most_common(1)[0][0] if sizes else 0.0


def split_page(rows: list[dict], size: float) -> tuple[list[dict], list[dict]]:
    """The page's own text, and the footnotes in smaller type below it."""
    cut = len(rows)
    while cut and rows[cut - 1]["size"] < size - 0.9:
        cut -= 1
    main = [r for r in rows[:cut] if not (r["size"] < size - 1.5 and MARKERS.match(r["text"]))
            and not (FILE_NUMBER.match(r["text"]) and r["size"] < size - 0.9)]
    return main, [r for r in rows[cut:] if not (len(r["text"]) > 4 and FILE_NUMBER.match(r["text"]))]


def footnotes(rows: list[dict], page: int) -> list[dict]:
    out: list[dict] = []
    for row in rows:
        text = row["text"]
        if MARKERS.match(text):
            out.append({"marker": text, "page": page, "text": ""})
        elif out:
            joint = "" if out[-1]["text"].endswith("-") and "http" in out[-1]["text"] else " "
            out[-1]["text"] = f"{out[-1]['text']}{joint}{text}".strip()
        else:
            out.append({"marker": None, "page": page, "text": text})
    return [{**note, "text": mask(note["text"])} for note in out if note["text"]]


def follows(number: str, before: str | None) -> bool:
    """A real paragraph number continues the count or starts again at 1. A line of wrapped text does not."""
    count = int(number.lstrip("A"))
    return before is None or count == 1 or 0 < count - int(before.lstrip("A")) <= 3


def blocks(rows: list[dict], size: float, counter: list) -> list[dict]:
    """Rows of one page grouped into paragraphs by numbering and white space. `counter` holds the last number."""
    out: list[dict] = []
    last = None
    for row in rows:
        text = row["text"].strip()
        gap = last is None or last["y"] - row["y"] > 1.55 * size
        moved = last is not None and abs(row["x"] - last["x"]) > 3
        number = NUMBER.match(text) if gap or moved else None
        # A wrapped line can begin with a number and a full stop ("31. The ..."). A hanging number or A7 cannot be one.
        if number and ("|" in number[0] or number[0][0] == "A" or follows(number[1], counter[0])):
            counter[0] = number[1] or number[2]
            out.append({"number": number[1] or number[2], "text": text[number.end():], "gap": gap, "x": row["x"], "size": row["size"], "lines": 1})
        elif SUB_ITEM.match(text) and (gap or moved or LIST_GOES_ON.search(last["text"])) and out:
            out[-1]["text"] += "\n" + text.replace(" | ", " ", 1)
            out[-1]["lines"] += 1
            out[-1]["sub"] = True
        elif out and not gap and (abs(row["size"] - out[-1]["size"]) < 0.8):
            out[-1]["text"] += ("\n" if " | " in text else " ") + text
            out[-1]["lines"] += 1
        else:
            out.append({"number": None, "text": text, "gap": gap, "x": row["x"], "size": row["size"], "lines": 1})
        last = row
    return out


def is_heading(block: dict, size: float) -> bool:
    text = block["text"]
    if block["number"] or block.get("sub") or " | " in text or not text[:1].isupper():
        return False
    return block["size"] > size + 0.9 or (block["lines"] <= 2 and len(text) < 150 and text[-1] not in ".;:,")


def read_letter(data: bytes) -> dict:
    """Paragraphs, footnotes and the pages that could not be read."""
    pages = read_pdf(data)
    size = body_size(pages)
    letter: dict = {"letter_date": None, "heading": None, "pages": len(pages), "unreadable_pages": [], "passages": [], "footnotes": []}
    section, start = None, True
    counter: list = [None]
    for page in pages:
        rows = [r for r in page["rows"] if r["way"] == 0 and not r["hidden"]]
        greeting = next((r["y"] for r in rows if SALUTATION.match(r["text"])), None)
        hidden = [r for r in page["rows"] if r["way"] == 0 and r["hidden"] and (greeting is None or r["y"] < greeting)]
        signed = any(SIGN_OFF.match(r["text"]) for r in rows)
        if not rows or (page["unreadable"] and not signed) or hidden:
            letter["unreadable_pages"].append({"page": page["page"], "reason": page["unreadable"] or f"{len(hidden)} lines are struck out, covered or hidden in the document and are left out"})
        if not rows:
            continue
        main, notes = split_page(rows, size)
        letter["footnotes"] += footnotes(notes, page["page"])
        if page["page"] == 1:
            header = (r for r in main[:6] if greeting is None or r["y"] > greeting)
            letter["letter_date"] = next((d for r in header for d in dates_in(r["text"])), None)
        hello = next((i for i, r in enumerate(main) if SALUTATION.match(r["text"])), None)
        if hello is not None:
            main, start = main[hello + 1:], True
        elif page["page"] == 1:
            # Notices without a greeting: drop the date and the short address lines above the title.
            title = next((i for i, r in enumerate(main) if r["size"] > size + 0.9 or len(r["text"]) > 60), 0)
            main = main[title:]
        end = next((i for i, r in enumerate(main) if SIGN_OFF.match(r["text"])), len(main))
        found = blocks(main[:end], size, counter)
        for block in found:
            text = re.sub(r"[ \t]+", " ", block["text"]).strip()
            if CONTACT.search(text):
                continue
            if start:
                start = False
                if letter["heading"] is None:
                    letter["heading"] = mask(text)
                    if not block["number"]:
                        continue
                else:
                    section = "Attached letter: " + mask(text)
                    continue
            unfinished = letter["passages"] and letter["passages"][-1]["text"][-1] not in ".;:?”’)"
            if is_heading(block, size) and not (unfinished and block is found[0]):
                section = mask(text)
                continue
            before = letter["passages"][-1] if letter["passages"] else None
            item = SUB_ITEM.match(text)
            if before and not block["number"] and (item or text[:1].islower() or before["text"][-1] not in ".;:"):
                before["text"] = mask(before["text"] + ("\n" if item else " ") + text)
                before["dates"] = dates_in(before["text"].replace("\n", " "))
                continue
            letter["passages"].append({"section": section, "paragraph": block["number"], "page": page["page"],
                                       "text": mask(text), "dates": dates_in(text.replace("\n", " "))})
    return letter


__all__ = ["dates_in", "mask", "read_letter"]
