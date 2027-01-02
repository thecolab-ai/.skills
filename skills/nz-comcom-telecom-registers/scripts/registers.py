#!/usr/bin/env python3
"""Read the rows of the Commerce Commission's two telecommunications registers from their PDFs."""
from __future__ import annotations

import re
from datetime import datetime

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = rf"\d{{1,2}} (?:{MONTHS}) \d{{4}}"
ENTRY = re.compile(rf"^(?:(?P<name>.+?)\s*\|?\s*)??(?P<date>{DATE})(?:\s*\|?\s*(?P<rest>\S.*))?$")
UPDATED = re.compile(rf"last updated?:?\s*((?:\d{{1,2}} )?(?:{MONTHS}) \d{{4}})", re.I)
MARKERS = re.compile(r"^\d+(?:\s*,\s*\d+)*$")
STATUS = re.compile(r"^(Removed|Maintained|Updated)\b", re.I)


def iso(text: str) -> str:
    """'3 May 2026' as 2026-05-03, 'April 2025' as 2025-04."""
    return datetime.strptime(text, "%d %B %Y").date().isoformat() if text[0].isdigit() else datetime.strptime(text, "%B %Y").strftime("%Y-%m")


def footnotes(rows: list[dict], size: float) -> dict[str, str]:
    """Numbered notes in small type at the foot of a page."""
    notes, current = {}, None
    cut = len(rows)
    while cut and rows[cut - 1]["size"] < size - 1.5:
        cut -= 1
    for row in rows[cut:]:
        text = row["text"].strip()
        if MARKERS.match(text):
            current = text
            notes[current] = ""
        elif current and not re.fullmatch(r"\d{5,}(\.\d+)?", text):
            notes[current] = f"{notes[current]} {text}".strip()
    return notes


def read_register(pages: list[dict], columns: str) -> dict:
    """Entries, notes and dates. `columns` is the table's first heading: 'User name' or 'Company'."""
    entries, problems, updated = [], [], None
    for page in pages:
        rows = [r for r in page["rows"] if r["way"] == 0 and not r["hidden"]]
        if page["unreadable"]:
            problems.append(f"page {page['page']}: {page['unreadable']}")
        found = next((UPDATED.search(r["text"]) for r in rows if UPDATED.search(r["text"])), None)
        updated = updated or (found and found[1])
        head = next((r["y"] for r in rows if r["text"].startswith(columns)), None)
        # Dates above the column headings, such as "Last update", are not entries.
        dated = [r for r in rows if ENTRY.match(r["text"]) and r["size"] > 10.5 and (head is None or r["y"] < head) and not UPDATED.search(r["text"])]
        if not dated:
            if not page["unreadable"] and rows:
                problems.append(f"page {page['page']}: no dated entries recognised")
            continue
        size = dated[0]["size"]
        notes = footnotes(rows, size)
        first = head if head is not None else dated[0]["y"] + size
        lines = []
        for row in dated:
            match = ENTRY.match(row["text"])
            try:
                day = iso(match["date"])
            except ValueError:
                problems.append(f"page {page['page']}: invalid date {match['date']}")
                day = None  # Keep the position so wrapped names cannot attach to neighbours.
            lines.append({"y": row["y"], "name": [(row["y"], match["name"])] if match["name"] else [], "date": day,
                          "rest": [c.strip() for c in (match["rest"] or "").split("|") if c.strip()], "side": [], "marks": []})
        foot = min((r["y"] for r in rows if r["size"] < size - 1.5 and not MARKERS.match(r["text"])), default=-1e9)
        for row in rows:
            if row in dated or not foot < row["y"] < first:
                continue
            near = min(lines, key=lambda line: abs(line["y"] - row["y"]))
            if abs(near["y"] - row["y"]) > 1.3 * size:
                if row["size"] > size - 1.5:
                    problems.append(f"page {page['page']}: could not read '{row['text'][:80]}'")
            elif MARKERS.match(row["text"]) and row["size"] < size - 1.5:
                near["marks"] += re.findall(r"\d+", row["text"])
            else:
                near["name" if row["x"] < 200 else "side"].append((row["y"], row["text"]))
        for line in lines:
            if not line["date"]:
                continue
            name = " ".join(text for _, text in sorted(line["name"], key=lambda part: -part[0]))
            side = " ".join(text for _, text in sorted(line["side"], key=lambda part: -part[0]))
            if not name:
                problems.append(f"page {page['page']}: an entry dated {line['date']} has no name")
                continue
            status, comment = side or None, None
            for cell in line["rest"]:
                if status is None and STATUS.match(cell):
                    status = cell
                else:
                    comment = f"{comment} {cell}" if comment else cell
            missing = [m for m in line["marks"] if not notes.get(m)]
            if missing:
                problems.append(f"page {page['page']}: footnote {', '.join(missing)} for {name} was not found")
            entries.append({"missing_note": bool(missing), "name": name, "date": line["date"], "status": status, "comment": comment,
                            "footnotes": [notes[m] for m in line["marks"] if notes.get(m)], "page": page["page"]})
    return {"entries": entries, "updated": updated, "problems": problems}
