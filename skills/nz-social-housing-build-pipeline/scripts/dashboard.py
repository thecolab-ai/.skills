"""Read the regional blocks of the one-page housing delivery dashboard by where the words sit on the page."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from core import changed, fold
from pdf_text import PdfError, read_pdf

REGIONS = ("Northland", "Auckland", "Waikato", "Bay of Plenty", "East Coast", "Hawke's Bay", "Taranaki", "Manawatū/Whanganui", "Wellington",
           "Tasman/Nelson/Marlborough", "West Coast", "Canterbury", "Otago", "Southland")
COLUMNS = ("approved", "delivered", "expected")
PROGRAMMES = {"SH": "social", "MH": "maori"}
BLOCK_WIDTH = 170  # points from a block's row labels to its last column

Word = tuple[str, float, float, Any]  # text, left, right, why hidden


def nearby(row: dict[str, Any], left: float) -> list[Word]:
    return [word for word in row["words"] if left - 6 <= word[1] < left + BLOCK_WIDTH]


def figures(row: dict[str, Any], left: float) -> dict[str, Word]:
    """The three whole numbers right of a label, in order."""
    words = [word for word in nearby(row, left) if word[1] > left + 5]
    if len(words) != 3 or any(word[3] or not re.fullmatch(r"\d{1,3}(,\d{3})*|\d+", word[0].rstrip("*")) for word in words):
        raise ValueError(f"expected three figures, found '{' '.join(word[0] for word in words)}'")
    return dict(zip(COLUMNS, words))


def count(word: Word) -> int:
    return int(word[0].rstrip("*").replace(",", ""))


def block(rows: list[dict[str, Any]], at: int, left: float) -> tuple[str, dict[str, dict[str, int]]]:
    """(region, {programme: {column: homes}}) for the block whose first row label is on rows[at]."""
    head = next((i for i in range(at - 1, -1, -1) if [word[0] for word in nearby(rows[i], left)] == ["Approved", "Delivered", "Expected"]), None)
    if head is None or rows[head]["y"] - rows[at]["y"] > 40:
        raise ValueError("no Approved, Delivered, Expected headings above it")
    above = next((row for row in reversed(rows[:head]) if nearby(row, left) and row["y"] - rows[head]["y"] > 5), None)
    title = " ".join(word[0] for word in nearby(above, left)) if above and above["y"] - rows[head]["y"] < 40 else ""
    region = next((name for name in REGIONS if fold(name) == fold(title)), None)
    if region is None:
        raise ValueError(f"unknown region '{title}'")
    found: dict[str, dict[str, int]] = {}
    # Editions to June 2026 star some approved figures, meaning homes contracted.
    labels = {"SH": "social", "MH": "maori", "Total": "total"}
    for row in rows[at:]:
        label = next((word for word in row["words"] if abs(word[1] - left) < 6 and word[0] in labels), None)
        if label is None:
            continue
        if labels[label[0]] in found or rows[at]["y"] - row["y"] > 60:
            break
        numbers = figures(row, left)
        for heading, number in zip(nearby(rows[head], left), numbers.values()):
            if not heading[1] - 12 < (number[1] + number[2]) / 2 < heading[2] + 12:
                raise ValueError(f"{region}: {number[0]} is not under the {heading[0]} heading")
        found[labels[label[0]]] = {name: count(word) for name, word in numbers.items()}
        found[labels[label[0]]]["contracted"] = numbers["approved"][0].endswith("*")
    if set(found) != {"social", "maori", "total"}:
        raise ValueError(f"{region}: the SH, MH and Total rows are not all there")
    return region, found


def stated_date(text: str, programme: str) -> str | None:
    found = re.search(rf"\({programme}\) data as (?:of|at) (\d{{1,2}}) ([A-Za-z]+) ?(\d{{4}})", text)
    if not found:
        return None
    try:
        return datetime.strptime(" ".join(found.groups()), "%d %B %Y").date().isoformat()
    except ValueError:
        return None


def read_dashboard(body: bytes, url: str, month: str) -> dict[str, Any]:
    """{regions: {region: {programme: {column: homes}}}, dates, pathways, warnings, skipped}"""
    try:
        pages = read_pdf(body)
    except PdfError as exc:
        raise changed(f"the dashboard PDF can't be read: {exc}", url) from exc
    if len(pages) != 1 or pages[0]["unreadable"]:
        raise changed(f"the dashboard is not one page of text ({pages[0]['unreadable'] or len(pages)})" if pages else "the dashboard PDF has no pages", url)
    rows = [row for row in pages[0]["rows"] if row["way"] == 0]
    text = "\n".join(row["text"] for row in rows)
    regions: dict[str, dict[str, dict[str, int]]] = {}
    warnings: list[str] = []
    skipped: list[str] = []
    for at, row in enumerate(rows):
        for word in row["words"]:
            if word[0] != "SH":
                continue
            try:
                region, found = block(rows, at, word[1])
                if region in regions:
                    raise ValueError(f"{region} appears twice")
                regions[region] = found
            except ValueError as exc:
                skipped.append(f"regional block at {word[1]:.0f},{row['y']:.0f}: {exc}")
    if len(regions) < len(REGIONS) - 2:
        raise changed(f"only {len(regions)} of {len(REGIONS)} regions could be read from the dashboard: {'; '.join(skipped[:3])}", url)
    missing = [name for name in REGIONS if name not in regions]
    if missing and not skipped:
        skipped = [f"no block found for {name}" for name in missing]
    for region, found in regions.items():
        for column in COLUMNS:
            parts, total = found["social"][column] + found["maori"][column], found["total"][column]
            if parts != total:
                warnings.append(f"{region}: the published total for {column} is {total}, but its social and Māori housing rows add to {parts}.")
    dates = {}
    for code, programme in PROGRAMMES.items():
        stated = stated_date(text, code)
        year, number = int(month[:4]), int(month[5:7])
        if stated is None:
            warnings.append(f"The dashboard's own date for its {programme.replace('maori', 'Māori')} housing data could not be read.")
        elif abs((date.fromisoformat(stated) - date(year, number, 28)).days) > 70:
            warnings.append(f"The dashboard for {month} says its {programme.replace('maori', 'Māori')} housing data is as of {stated}, which looks like a mistake in the source.")
        dates[programme] = stated
    pathways = {}
    for name, pattern in (("Budget 2024 social housing", r"Budget 2024 social housing ?\| ?([\d,]+) homes"), ("Budget 2025 social housing Auckland", r"Budget 2025 social housing Auckland ?\| ?([\d,]+) homes"),
                          ("Māori housing", r"Māori housing ?\| ?([\d,]+) homes")):
        hit = re.search(pattern, text)
        pathways[name] = int(hit[1].replace(",", "")) if hit else None
    if not missing:
        for programme, names in (("social", ("Budget 2024 social housing", "Budget 2025 social housing Auckland")), ("maori", ("Māori housing",))):
            stated_total = None if None in [pathways[name] for name in names] else sum(pathways[name] for name in names)
            added = sum(found[programme]["expected"] for found in regions.values())
            if stated_total is not None and stated_total != added:
                warnings.append(f"The {programme.replace('maori', 'Māori')} housing regions add to {added} expected homes, but the dashboard's own national figure is {stated_total}.")
    return {"regions": regions, "dates": dates, "pathways": pathways, "warnings": warnings, "skipped": skipped}
