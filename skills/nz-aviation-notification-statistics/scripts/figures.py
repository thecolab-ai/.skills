"""Finds the notification counts in a TAIC annual report. The place and the form changed over the years."""
from __future__ import annotations

import re
from typing import Any, Iterator

from pdf_text import Document, PageReader

MODES = ("aviation", "rail", "maritime")
MEASURES = ("notifications_received", "active_domestic_inquiries", "reports_considered", "reports_published")
YEARS = r"20\d\d/\d\d 20\d\d/\d\d"
FIGURE = re.compile(r"([\d,]+) notifications received ([\d,]+) active domestic inquiries ([\d,]+) reports considered ([\d,]+) reports published")


def number(text: str) -> int:
    if not re.fullmatch(r"\d{1,3}(,\d{3})*", text):
        raise ValueError(f"{text!r} is not a count")
    return int(text.replace(",", ""))


def pages(data: bytes) -> Iterator[list[dict]]:
    """Lines of each page, top to bottom, with words as (centre, text).

    Text the reader cannot prove visible is kept: the counts in the 2022/23 figure sit on
    overlapping shapes. The totals are checked against their parts instead.
    """
    doc = Document(data)
    for number_, page in enumerate(doc.pages(), 1):
        reader, rows, found = PageReader(doc, page), [], []
        reader.rows()
        for glyph in sorted((g for g in reader.glyphs if g[0] == 0), key=lambda g: (-g[2], g[1])):
            if rows and abs(rows[-1][0][2] - glyph[2]) < 3:
                rows[-1].append(glyph)
            else:
                rows.append([glyph])
        for row in rows:
            words: list[list] = []
            end = None
            for _, x, _, width, size, char in sorted(row, key=lambda g: g[1]):
                if not char.strip():
                    end = None
                    continue
                if end is None or x - end > size * 0.2:
                    words.append([x, char, x + width])
                else:
                    words[-1][1] += char
                    words[-1][2] = x + width
                end = x + width
            if words:
                found.append({"page": number_, "y": row[0][2], "words": [((a + b) / 2, w) for a, w, b in words], "text": " ".join(w for _, w, _ in words)})
        yield found


def figure(page: list[dict]) -> dict[str, dict[str, int]] | None:
    """Figure 1 since 2021/22: four totals in one column, each split by mode in the next."""
    at = {w: x for line in page for x, w in line["words"] if w in ("Total", "Aviation", "Rail", "Maritime")}
    order = [w.lower() for line in page for _, w in line["words"] if w in ("Aviation", "Rail", "Maritime")]
    if not {"Total", "Aviation"} <= set(at) or order != list(MODES):
        return None
    column = " ".join(w for line in page for x, w in line["words"] if abs(x - at["Total"]) < 45)
    totals = FIGURE.search(column)
    if not totals:
        return None
    split = [w for line in page for x, w in line["words"] if abs(x - at["Rail"]) < 12 and re.fullmatch(r"[\d,]+", w)]
    if len(split) != 12:
        raise ValueError(f"Figure 1 has {len(split)} counts by mode, not 12")
    out: dict[str, dict[str, int]] = {mode: {} for mode in (*MODES, "total")}
    for i, measure in enumerate(MEASURES):
        for mode, value in zip(MODES, split[i * 3:i * 3 + 3]):
            out[mode][measure] = number(value)
        out["total"][measure] = number(totals[i + 1])
    return out


def read(data: bytes, year: str) -> dict[str, Any]:
    """Counts by mode for one financial year, such as 2025/26, and the PDF pages they are on."""
    counts: dict[str, dict[str, int]] = {}
    where: list[int] = []
    for page in pages(data):
        text = " ".join(line["text"] for line in page)
        if not page:
            continue
        if "Figure 1: The Commission\u2019s work" in text and (found := figure(page)):
            if year not in text:
                raise ValueError(f"Figure 1 is not for {year}")
            counts, where = found, [page[0]["page"]]
            break
        if "Table 1: Notifications received and inquiries opened" in text and re.search(YEARS, text):
            # 2016/17 and 2017/18: this year is in the first columns, last year in the rest
            counts = {}
            years = next(line["text"] for line in page if re.fullmatch(YEARS, line["text"]))
            for line in page:
                cells = re.match(r"(Air|Rail|Maritime|Total) ([\d,]+) ([\d,]+) ([\d,]+) ", line["text"])
                if cells and len(counts) < 4:
                    counts[{"Air": "aviation"}.get(cells[1], cells[1].lower())] = {"notifications_received": number(cells[2]), "inquiries_opened": number(cells[3])}
            if years.split()[0] != year or len(counts) != 4:
                raise ValueError(f"Table 1 is not for {year}")
            where = [page[0]["page"]]
            break
        # 2018/19 to 2020/21: one sentence for each mode, and one for the total
        for found in re.finditer(r"Over the year, the (aviation|rail|maritime) mode received ([\d,]+) notifications, compared", text):
            counts[found[1]] = {"notifications_received": number(found[2])}
            where.append(page[0]["page"])
        overall = re.search(rf"During {year}, we received ([\d,]+) notifications of accidents", text)
        if overall:
            counts["total"] = {"notifications_received": number(overall[1])}
            where.append(page[0]["page"])
        if len(counts) == 4:
            break
    if len(counts) != 4:
        raise ValueError("the notification counts were not found, so the report's layout has probably changed")
    return {"counts": counts, "pages": where}
