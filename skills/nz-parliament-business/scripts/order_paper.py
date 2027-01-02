#!/usr/bin/env python3
"""Read the orders of the day from an Order Paper PDF by the position of its printed columns."""
from __future__ import annotations

import re

from pdf_text import Document, PageReader, PdfError

BILL = re.compile(r"\d{1,4}[-–]\d+[A-Z]*")
DAY = re.compile(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, \d{1,2} \w+ \d{4}")
SECTION = re.compile(r".* orders of the day")


def lines(data: bytes):
    """(page, [(x, end, word)], y, size) for every printed row of the document."""
    doc = Document(data)
    for number, page in enumerate(doc.pages(), 1):
        reader = PageReader(doc, page)
        reader.rows()
        glyphs = [g for i, g in enumerate(reader.glyphs) if g[0] == 0 and i not in reader.unseen]
        rows: list[list[tuple]] = []
        for glyph in sorted(glyphs, key=lambda g: (-g[2], g[1])):
            if not glyph[5].strip():
                continue
            if rows and abs(rows[-1][0][2] - glyph[2]) <= 2:
                rows[-1].append(glyph)
            else:
                rows.append([glyph])
        blanks = [(g[1], g[2]) for g in glyphs if not g[5].strip()]
        for row in rows:
            row.sort(key=lambda g: g[1])
            y, size = row[0][2], max(g[4] for g in row)
            spaces = [x for x, height in blanks if abs(height - y) <= 2]
            words, end, last = [], None, None
            for _, x, _, width, _, char in (g[:6] for g in row):
                if last == char and end is not None and x < end - width / 2:
                    continue  # the same letter drawn twice for bold
                gap = end is None or x - end > 0.13 * size or any(end - 0.5 <= s < x for s in spaces)
                if gap:
                    words.append([x, x + width, char])
                else:
                    words[-1][1:] = [x + width, words[-1][2] + char]
                end, last = x + width, char
            yield number, words, y, size


def join(words) -> str:
    return " ".join(word for _, _, word in words)


def header(rows, at) -> dict[str, float] | None:
    """Where the columns start, from the 'Name of bill / Stage of consideration / Bill no / Times' heading."""
    found = {}
    for _, words, _, _ in rows[at:at + 3]:
        for x, _, word in words:
            if word in ("Name", "Stage", "Bill", "Times"):
                found.setdefault(word, x)
    return found if len(found) == 4 else None


def parse(data: bytes) -> dict:
    """The number, date, sitting hours, order of business and orders of the day of one paper."""
    try:
        rows = list(lines(data))
    except (PdfError, RecursionError, IndexError, TypeError, AttributeError, KeyError) as exc:
        raise ValueError(f"the Order Paper PDF cannot be read: {exc}") from exc
    cover = [join(words) for page, words, _, _ in rows if page == 1]
    paper = next((m[1] for line in cover if (m := re.fullmatch(r"No (\d+)", line))), None)
    date = next((line for line in cover if DAY.fullmatch(line)), None)
    hours = next((line for line in cover if line.lower().startswith("sitting hours")), None)
    if not paper or not date or "Order of Business" not in cover:
        raise ValueError("the Order Paper's cover page has changed")
    start = cover.index("Order of Business")
    items, skipped, section, note, cols, item, last = [], [], None, None, None, None, None
    available = numbered = True
    symbols, skip = {}, 0
    for at, (page, words, y, size) in enumerate(rows):
        line = join(words)
        if page == 1:
            continue
        if skip:
            skip -= 1
            continue
        if DAY.search(line) and re.fullmatch(r"(?:\d+ )?" + DAY.pattern + r"(?: \d+)?", line):
            last = None  # the running head of a page
            continue
        if line == "Notices of motion":
            break
        if SECTION.fullmatch(line) and size > 13:
            section, note, available, numbered, item = line, None, True, True, None
            cols = header(rows, at + 1)
            if not cols:
                raise ValueError(f"no column headings under {line!r}")
            continue
        if line == "Business not available for debate":
            available, numbered, item = False, False, None
            continue
        if section is None or line == "Business before the House":
            continue
        if size > 13:  # another list, such as "Extended sitting", which has no order numbers
            section, note, available, numbered, item = line, "", True, False, None
            continue
        if note == "" and size < 10.3 and item is None:
            note = line
            continue
        if words[0][2] in ("Name", "Minister", "Member", "Members", "Stage") and cols and size < 10.3:
            continue
        mark = re.match(r"([*†‡#]+) (.+)", line)
        if mark and words[0][0] < cols["Name"] - 3:
            symbols[mark[1]] = mark[2]
            item = None
            continue
        number, name, stage, bill, times = [], [], [], [], []
        for word in words:
            x = word[0]
            if x < cols["Name"] - 3:
                number.append(word)
            elif x >= cols["Times"] - 3:
                times.append(word)
            elif x >= cols["Bill"] - 3 and BILL.fullmatch(word[2]):
                bill.append(word)
            elif stage or (x >= cols["Stage"] - 3 and (not name or x - name[-1][1] > 0.55 * size)):
                stage.append(word)
            else:
                name.append(word)
        if number:
            if not re.fullmatch(r"\d+(?: ?[-–] ?\d+)?", join(number)):
                skipped.append(f"page {page}: {line[:80]}")
                item = None
                continue
        # One order can hold several bills, each starting a paragraph with its own bill number.
        fresh = last is None or last - y > 1.38 * size
        if number or (bill and (not numbered or item and item["bill"] and fresh)) or (item is None and name and not numbered):
            shared = item["number"] if item and numbered and not number else None
            item = dict(section=section, note=note or None, number=join(number) or shared, available=available, page=page,
                        name=[], bill=[], stage=[], times=[], who=None)
            items.append(item)
            last = None
        if item is None:
            skipped.append(f"page {page}: {line[:80]}")
            continue
        if name:
            # A wider gap than normal line spacing starts a new paragraph.
            if last is None or last - y > 1.38 * size or not item["name"]:
                item["name"].append(join(name))
            else:
                item["name"][-1] += " " + join(name)
            if stage and item["who"] is None and len(item["name"]) > 1:
                item["who"] = len(item["name"]) - 1
            last = y
        for field, value in (("stage", stage), ("bill", bill), ("times", times)):
            if value:
                item[field].append(join(value))
    orders = []
    for item in items:
        if not item["name"]:
            skipped.append(f"page {item['page']}: order {item['number']} has no title")
            continue
        who = item["who"]
        orders.append(dict(
            section=item["section"], section_note=item["note"], order=item["number"], title=item["name"][0],
            in_charge=item["name"][who] if who else None, stage=" ".join(item["stage"]) or None,
            bill_no=" ".join(item["bill"]) or None, debate_time=" ".join(item["times"]) or None,
            available_for_debate=item["available"],
            details=[text for n, text in enumerate(item["name"]) if n and n != who]))
    if not orders:
        raise ValueError("no orders of the day could be read from the Order Paper")
    return dict(paper=paper, date=date, hours=hours, business=cover[start + 1:], orders=orders,
                symbols=symbols, skipped=skipped)
