#!/usr/bin/env python3
"""Read the Commerce Commission's year-by-year statistics tables from their PDFs."""
from __future__ import annotations

import re

YEAR = re.compile(r"\b(\d\d)/(\d\d)(?:\s+(HY))?")
SECTION = re.compile(r"^(.+?) \((s ?\d+[A-Z]*)\)$|^Section (\d+[A-Z]*) (.+)$")
VALUE = re.compile(r"(N/A|\d[\d,]*)\s?([⁰¹²³⁴⁵⁶⁷⁸⁹]*)")
VALUES = re.compile(r"^(?:(?:N/A|\d[\d,]*)\s?[⁰¹²³⁴⁵⁶⁷⁸⁹]*\s*)+$")
MARKS = "⁰¹²³⁴⁵⁶⁷⁸⁹"


class LayoutError(ValueError):
    pass


def years(text: str) -> list[dict]:
    out = []
    for first, second, half in YEAR.findall(text):
        start = 2000 + int(first)
        if (start + 1) % 100 != int(second):
            raise LayoutError(f"a year heading reads {first}/{second}")
        out.append({"financial_year": f"{start}/{second}", "period": "half year to 31 December" if half else "full year to 30 June",
                    "period_end": f"{start}-12-31" if half else f"{start + 1}-06-30"})
    return out


def read_table(rows: list[dict]) -> dict:
    """Year headings, and one record per measure. Every figure is matched to its heading by position."""
    # The page is turned on its side, so use the direction most of its text runs in.
    ways = [r["way"] for r in rows]
    rows = [r for r in rows if r["way"] == max(set(ways), key=ways.count) and not r["hidden"]]
    head = next((r for r in rows if r["text"].startswith("Financial year")), None)
    if not head:
        raise LayoutError("no 'Financial year' heading")
    columns = years(head["text"])
    if len(columns) < 20 or not re.search(r"Total\s*³?\s*$", head["text"]) or [c["period_end"] for c in columns] != sorted({c["period_end"] for c in columns}):
        raise LayoutError("the year headings are not as expected")
    places = [x for x, (text, _) in zip(head["at"], head["cells"]) if YEAR.match(text)]
    if len(places) < 11 or not any(c["period_end"].endswith("06-30") for c in columns):
        raise LayoutError("no usable column positions or full year")
    pitch = (places[10] - places[0]) / 10
    edge = places[0] - pitch
    end = next((r["y"] for r in rows if r["text"].strip() == "Notes"), -1e9)

    lines, labels, sections, absent, problems = [], [], [], [], []
    for row in rows:
        if not end < row["y"] < head["y"]:
            continue
        label, figures, start = [], [], None
        for (text, _), x in zip(row["cells"], row["at"]):
            text = text.strip()
            if text.startswith("Not applicable"):
                absent.append((row["y"], text))
            elif x < edge and not VALUES.match(text):
                label.append(text)
            elif VALUES.match(text):
                start = x if start is None else start
                figures += VALUE.findall(text)
            else:
                problems.append(f"could not read '{text[:60]}'")
        text = " ".join(label)
        found = SECTION.match(text)
        if figures:
            lines.append({"y": row["y"], "size": row["size"], "label": [(row["y"], text)] if text else [], "figures": figures, "start": start})
        elif found:
            sections.append((row["y"], (found[1] or found[4].capitalize()).strip(), (found[2] or f"s {found[3]}").replace("s", "section", 1)))
        elif text:
            labels.append((row["y"], text))
    if not lines:
        raise LayoutError("no figures under the year headings")
    for y, text in labels:
        near = min(lines, key=lambda line: abs(line["y"] - y))
        if abs(near["y"] - y) > 3 * near["size"]:
            problems.append(f"could not place '{text[:60]}'")
        else:
            near["label"].append((y, text))

    records = []
    for line in lines:
        name = " ".join(text for _, text in sorted(line["label"], key=lambda part: -part[0]))
        name, marks = re.sub(rf"\s*[{MARKS}]+", "", name).strip(), "".join(re.findall(rf"[{MARKS}]", name))
        section = next((s for s in reversed(sections) if s[0] > line["y"]), None)
        *cells, total = line["figures"]
        gap = len(columns) - len(cells)
        # The first figure must stand under the heading it is given to.
        if not name or not section or gap < 0 or gap >= len(places) or abs(line["start"] - places[gap]) > pitch * 0.6:
            problems.append(f"the figures for '{name or 'a row without a label'}' do not line up with the years")
            continue
        below = max((s[0] for s in sections if s[0] < line["y"]), default=-1e9)
        # Only the regime and interim-authorisation notes span multiple rows.
        reasons = [(y, text) for y, text in absent if below < y < section[0] and
                   (y == line["y"] or "regime did not exist" in text
                    or ("interim or provisional" in text and "Interim (or Provisional)" in name))]
        reason = min(reasons, key=lambda part: abs(part[0] - line["y"]))[1] if gap and reasons else None
        if gap and not reason:
            problems.append(f"unexplained blank years for '{name}' ({section[1]})")
        values = [{**column, "value": None, "published": reason or "blank"} for column in columns[:gap]]
        for column, (text, mark) in zip(columns[gap:], cells):
            values.append({**column, "value": int(text.replace(",", "")) if text != "N/A" else None, "published": text, **({"note_marks": mark} if mark else {})})
        days = "working days" in name.casefold()
        record = {"section": section[1], "act_section": section[2], "measure": name, "unit": "working days, average" if days else "number",
                  "note_marks": marks, "values": values, "total_all_years": None if total[0] == "N/A" else int(total[0].replace(",", ""))}
        if not days and sum(v["value"] or 0 for v in values) != record["total_all_years"]:
            problems.append(f"the years for '{name}' ({section[1]}) do not add to the published total")
        records.append(record)
    for record in records:
        if record["unit"] != "number":
            decided = next((r for r in records if r["section"] == record["section"] and r["measure"] == "Total applications decided"), None)
            for value, count in zip(record["values"], decided["values"] if decided else []):
                if value["value"] == 0 and count["value"] == 0:
                    value["remark"] = "published as 0, but nothing was decided in this period"
    notes = {}
    for row in rows:
        found = re.match(rf"^([{MARKS}])\s*(.+)$", row["text"].strip())
        if row["y"] < end and found:
            notes[found[1]] = found[2].strip()
    return {"sections": [s[2] for s in sections], "columns": columns, "records": records, "notes": notes, "problems": problems}
