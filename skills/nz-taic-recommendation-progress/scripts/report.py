#!/usr/bin/env python3
"""Reads TAIC's recommendation progress report: every table row, and the text agencies wrote about it."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pdf_text import Document, PageReader

INQUIRY, NUMBER = r"[ARM]O-\d{4}-\d{3}(?:/\d+)?", r"\d{2,3}/\d{2}"
HEADINGS = {"Inquiry": "inquiry", "Number": "number", "Rec": "number", "Issued": "issued", "Date": "issued",
            "Recommendation": "recommendation", "Recipient": "recipient", "Response": "status", "Status": "status"}


def lines(data: bytes) -> list[dict]:
    """Text lines with each word's left edge. The tables can only be read by position."""
    doc, out = Document(data), []
    for page_number, page in enumerate(doc.pages(), 1):
        reader, rows = PageReader(doc, page), []
        reader.rows()
        glyphs = [g for i, g in enumerate(reader.glyphs) if g[0] == 0 and i not in reader.unseen]
        for glyph in sorted(glyphs, key=lambda g: (-g[2], g[1])):
            if rows and abs(rows[-1][0][2] - glyph[2]) < 3:
                rows[-1].append(glyph)
            else:
                rows.append([glyph])
        for row in rows:
            words, end = [], None
            for _, x, _, width, size, char in sorted(row, key=lambda g: g[1]):
                if not char.strip():
                    end = None
                elif end is None or x - end > size * 0.2:
                    words.append([x, char])
                    end = x + width
                else:
                    words[-1][1] += char
                    end = x + width
            if words:
                out.append({"page": page_number, "size": max(g[4] for g in row if g[5].strip()), "x": words[0][0],
                            "words": words, "text": " ".join(w for _, w in words)})
    return out


def when(text: str) -> str:
    for form in ("%d-%b-%y", "%d-%B-%y", "%d-%b-%Y"):
        try:
            return datetime.strptime(text.replace("-Sept-", "-Sep-"), form).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"{text!r} is not a date")


def table_heading(line: dict) -> list[tuple[float, str, str]]:
    """Columns of a table: left edge, meaning, and the words in the heading."""
    columns: list[list] = []
    for x, word in line["words"]:
        if word in HEADINGS and not (word == "Issued" and columns and columns[-1][2] == "Date"):
            columns.append([x, HEADINGS[word], word])
        elif columns:
            columns[-1][2] += " " + word
    return [tuple(c) for c in columns]


def read(data: bytes) -> dict[str, Any]:
    """The title, the tables with the row counts the report states for them, and the written responses."""
    agency, tables, notes, title = "", [], [], []
    table = columns = row = note = None
    naming, recipient, early = False, None, None
    for line in lines(data):
        text, size = line["text"], line["size"]
        if re.search(r"status report.*Page \d+$", text):
            continue
        if size >= 20:
            if line["page"] == 1:
                title.append(text)
            agency = f"{agency} {text}" if naming else text
            naming, table, columns, row, note = True, None, None, None, None
            continue
        naming = False
        if re.match(r"(Recommendations issued over|Update on recommendations previously)", text):
            table = {"agency": agency, "kind": "issued" if text.startswith("Rec") else "update", "stated": None, "implemented": None, "rows": [], "unread": []}
            tables.append(table)
            columns = row = note = recipient = early = None
            continue
        count = re.match(r"Number (issued|reported on|active over period|implemented):\s*(\d*)$", text)
        if count and table:
            table["implemented" if count[1] == "implemented" else "stated"] = int(count[2]) if count[2] else None
            continue
        if table and line["words"][0][1] == "Inquiry" and re.search(r"(Status|Response)", text):
            columns, note = table_heading(line), None  # repeated on each page, sometimes in the middle of a row
            continue
        if columns and line["x"] < 75:
            columns = None  # text at the page margin ends the table
        if columns:
            cells: list[list[str]] = [[] for _ in columns]
            for x, word in line["words"]:
                cells[max((i for i, c in enumerate(columns) if c[0] - 5 <= x), default=0)].append(word)
            joined = [" ".join(c) for c in cells]
            names = [c[1] + (" before" if c[1] == "status" and i == len(columns) - 2 else "") for i, c in enumerate(columns)]
            if text == "issued":
                continue  # second line of a wrapped heading
            if text.startswith("To "):  # rail tables name the recipient on a line of its own
                recipient, row = text[3:], None
            elif re.fullmatch(INQUIRY, joined[0]) and re.match(NUMBER, joined[1]):
                row = {"page": line["page"], "recipient": recipient, **dict(zip(names, joined))}
                if early and early[0] == line["page"]:  # a joint row can start with a line above its own number
                    row.update({k: f"{v} {row[k]}".strip() for k, v in early[1].items() if v})
                    table["unread"].pop()
                early = None
                table["rows"].append(row)
            elif text in ("Aviation", "Rail", "Maritime", "None"):
                row = None
            elif row:  # a cell running over several lines, or over a page
                row.update({k: f"{row[k]} {v}".strip() for k, v in zip(names, joined) if v})
            else:
                early = (line["page"], dict(zip(names, joined)))
                table["unread"].append(f"page {line['page']}: {text}")
            continue
        note = written(line, agency, note, notes)
    return {"title": " ".join(title), "tables": tables, "notes": notes}


def written(line: dict, agency: str, note: dict | None, notes: list[dict]) -> dict | None:
    """Collect an agency's response under the recommendation it is headed with. Other text belongs to no one."""
    text = line["text"]

    def begin(numbers: list[str], first: str) -> dict:
        begun = {"agency": agency, "numbers": [n.zfill(6) for n in numbers], "page": line["page"], "lines": [first] if first else []}
        notes.append(begun)
        return begun

    headed = re.match(rf"{INQUIRY} \(?({NUMBER})\)?(?: (.*))?$", text)
    if headed:
        return begin([headed[1]], headed[2] or "")
    titled = re.search(r"\(RO[^()]*\)$", text)
    if titled and re.search(rf"Rec {NUMBER}", titled[0]) or re.search(r" [-\u2013] \(RO[^()]*\)$", text):
        return begin(re.findall(NUMBER, titled[0]), "")
    if re.match(rf"Report {INQUIRY}, recommendation", text):
        return {"lines": []}  # the number opens the next line
    if note is not None and re.match(rf"{NUMBER} \(", text):
        return begin([re.match(NUMBER, text)[0]], text)
    if line["size"] >= 14 or re.match(rf"Transferred and joint|Implemented \(\d+\)|{INQUIRY}|Status for ", text):
        return None
    if note is not None:
        note["lines"].append(text)
    return note
