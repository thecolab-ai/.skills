"""Read the layout MSD uses in its published XLSX statistics workbooks.

Standard library only. The same file is used by msd-benefits-nz and
public-housing-nz (each skill is self-contained, so each carries a copy).

MSD sheets stack several tables. Two shapes matter:

* time series - one column per quarter or month ("Sep-26", "Nov 26" or an
  Excel date serial);
* snapshots - one period above a grid of measures ("Jobseeker Support | Number").

Anything that does not look like a number or a known marker raises
``WorkbookError`` rather than being guessed at.
"""
from __future__ import annotations

import datetime as dt
import io
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Any

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
MAX_SHEET_BYTES = 60 * 1024 * 1024

SUPPRESSED = "suppressed"
NOT_PUBLISHED = "not_published"


class WorkbookError(ValueError):
    """The workbook is not in the layout this reader understands."""


def text(raw: Any) -> str:
    return re.sub(r"\s+", " ", str(raw or "").replace("\xa0", " ")).strip()


def fold(raw: Any) -> str:
    """Case, macron and punctuation insensitive key: 'Ōpōtiki' -> 'opotiki'."""
    decomposed = unicodedata.normalize("NFKD", text(raw))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", plain.lower().replace("'", "").replace("’", "")).strip()


def period_key(period: str) -> tuple[int, int]:
    """Sort key for a canonical 'Mon_YY' period."""
    month, year = period.split("_")
    return 2000 + int(year), MONTHS.index(month.lower()) + 1


def make_period(month: int, year: int) -> str:
    return f"{MONTHS[month - 1].title()}_{year % 100:02d}"


def parse_period(raw: Any) -> str | None:
    """'Sep-26', 'Sep 26', 'September 2026', 'Sep_26', '2026-09' -> 'Sep_26'."""
    value = text(raw)
    match = re.fullmatch(r"([A-Za-z]{3,9})[-_ ]?'?(\d{4}|\d{2})", value)
    if match:
        name, year = match.group(1).lower(), int(match.group(2))
        if len(match.group(2)) == 4 and not 2000 <= year <= 2099:
            return None  # periods keep two digits, so 1926 would read as 2026
        full = [dt.date(2000, i, 1).strftime("%B").lower() for i in range(1, 13)]
        for index, month in enumerate(full, start=1):
            if name in (month, month[:3]) or (name == "sept" and index == 9):
                return make_period(index, year)
        return None
    match = re.fullmatch(r"(20\d{2})-(\d{2})(?:-\d{2})?", value)
    if match and 1 <= int(match.group(2)) <= 12:
        if len(value) == 10:
            try:
                dt.date.fromisoformat(value)
            except ValueError:
                return None
        return make_period(int(match.group(2)), int(match.group(1)))
    return None


def _serial_date(raw: Any) -> dt.date | None:
    """An Excel date serial between 2009 and 2036."""
    cell = text(raw)
    if re.fullmatch(r"4[0-9]{4}(?:\.0)?", cell):
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(cell)))
    return None


def value(raw: Any) -> tuple[int | float | None, str | None]:
    """(number, None), or (None, reason) when MSD published no number."""
    cell = text(raw)
    if not cell:
        return None, NOT_PUBLISHED
    if cell.lower() in {"s", "c", "<6", "<5", "<3"}:
        return None, SUPPRESSED
    if cell in {"-", "–", "..", "n/a", "N/A"}:
        return None, NOT_PUBLISHED
    try:
        number = float(cell.replace(",", "").replace("$", ""))
    except ValueError as exc:
        raise WorkbookError(f"unexpected value {cell[:40]!r} where a number was expected") from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise WorkbookError(f"non-finite value {cell[:40]!r}")
    return (int(number) if number.is_integer() else number), None


def count_item(raw: Any, name: str = "count") -> dict[str, Any]:
    """{'count': 5} or {'count': None, 'status': 'suppressed'}."""
    number, status = value(raw)
    return {name: number} if status is None else {name: None, "status": status}


def is_total(label: str) -> bool:
    return label.lower() == "total" or label.lower().startswith("total ")


@dataclass
class Row:
    group: str | None
    label: str
    raw_label: str
    cells: dict[Any, str]


@dataclass
class Table:
    sheet: str
    headings: list[str]
    corner: str
    columns: list[Any]
    period: str | None = None  # snapshots only
    rows: list[Row] = field(default_factory=list)

    @property
    def title(self) -> str:
        return " / ".join(self.headings)

    def find(self, label: str) -> Row | None:
        for row in self.rows:
            if fold(row.label) == fold(label):
                return row
        return None

    def total(self) -> Row:
        """The published 'Total' row. Never computed from the parts."""
        for row in reversed(self.rows):
            if is_total(row.label) and "recorded ethnicity" not in row.label.lower():
                return row
        raise WorkbookError(f"no published total in {self.sheet!r}")


def _column(ref: str) -> int:
    index = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):  # type: ignore[union-attr]
        index = index * 26 + ord(ch) - 64
    return index - 1


class Workbook:
    def __init__(self, body: bytes) -> None:
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(body))
            self._strings: list[str] = []
            if "xl/sharedStrings.xml" in self._zip.namelist():
                for item in ET.fromstring(self._read("xl/sharedStrings.xml")):
                    # Skip phonetic runs (rPh); join rich-text runs.
                    self._strings.append("".join(
                        node.text or ""
                        for part in item if part.tag in (f"{MAIN}t", f"{MAIN}r")
                        for node in ([part] if part.tag == f"{MAIN}t" else part.findall(f"{MAIN}t"))
                    ))
            rels = {r.attrib["Id"]: r.attrib["Target"] for r in ET.fromstring(self._read("xl/_rels/workbook.xml.rels"))}
            self.paths: dict[str, str] = {}
            for sheet in ET.fromstring(self._read("xl/workbook.xml")).iter(f"{MAIN}sheet"):
                target = rels[sheet.attrib[REL_ID]].lstrip("/")
                self.paths[sheet.attrib["name"]] = target if target.startswith("xl/") else f"xl/{target}"
        except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
            raise WorkbookError(f"not a readable XLSX workbook: {exc}") from exc
        if not self.paths:
            raise WorkbookError("workbook has no sheets")

    def _read(self, name: str) -> bytes:
        if self._zip.getinfo(name).file_size > MAX_SHEET_BYTES:
            raise WorkbookError(f"{name} is larger than expected")
        data = self._zip.read(name)
        if b"<!DOCTYPE" in data[:2048]:
            raise WorkbookError(f"{name} contains an unexpected document type")
        return data

    def rows(self, sheet: str) -> list[list[str]]:
        try:
            root = ET.fromstring(self._read(self.paths[sheet]))
        except (KeyError, ET.ParseError) as exc:
            raise WorkbookError(f"cannot read sheet {sheet!r}: {exc}") from exc
        out: list[list[str]] = []
        for row in root.iter(f"{MAIN}row"):
            number = int(row.attrib.get("r", len(out) + 1))
            while len(out) < number - 1:
                out.append([])
            cells: list[str] = []
            for cell in row.findall(f"{MAIN}c"):
                index = _column(cell.attrib["r"]) if "r" in cell.attrib else len(cells)
                cells.extend([""] * (index + 1 - len(cells)))
                kind = cell.attrib.get("t")
                node = cell.find(f"{MAIN}v")
                if kind == "inlineStr":
                    inline = cell.find(f"{MAIN}is")
                    content = "".join(inline.itertext()) if inline is not None else ""
                elif node is None or node.text is None:
                    content = ""
                elif kind == "s":
                    content = self._strings[int(node.text)]
                elif kind == "e":
                    raise WorkbookError(f"sheet {sheet!r} contains an Excel error value")
                else:
                    content = node.text
                cells[index] = content
            out.append(cells)
        return out

    def tables(self, sheet: str) -> list[Table]:
        return parse_tables(sheet, self.rows(sheet))

    def all_tables(self) -> list[Table]:
        return [table for sheet in self.paths for table in self.tables(sheet)]


def _blank(cell: str) -> bool:
    return text(cell) in {"", ".", ".."}


def _looks_like_value(raw: str) -> bool:
    try:
        value(raw)
    except WorkbookError:
        return False
    return True


def _header_periods(cells: list[str], filled: list[int]) -> dict[int, str]:
    """Periods in a row, or {} when the row is data.

    Counts such as 45,876 are also valid date serials. A serial is only read as
    a date beside a written period ("Sep-26"), or when every cell in the row is
    a serial and they step by exactly one month or one quarter.
    """
    written = {i: p for i in filled if (p := parse_period(cells[i]))}
    dates = {i: d for i in filled if (d := _serial_date(cells[i]))}
    if written:
        for i, day in dates.items():
            if day.day == 1 or (day + dt.timedelta(days=1)).day == 1:
                written[i] = make_period(day.month, day.year)
        return written
    run = [i for i in filled if dates and i >= min(dates)]
    if len(run) >= 3 and all(i in dates for i in run):
        months = [dates[i].year * 12 + dates[i].month for i in run]
        steps = {b - a for a, b in zip(months, months[1:])}
        if steps in ({1}, {3}):
            # MSD once typed "Dec-20" and Excel stored 20 December 2020, so the
            # day carries no meaning here.
            return {i: make_period(dates[i].month, dates[i].year) for i in run}
    return {}


def parse_tables(sheet: str, rows: list[list[str]]) -> list[Table]:
    tables: list[Table] = []
    current: Table | None = None
    columns: dict[int, Any] = {}
    first = 0
    group: str | None = None
    pending: list[str] = []
    index = 0
    while index < len(rows):
        cells = rows[index]
        index += 1
        filled = [i for i, cell in enumerate(cells) if not _blank(cell)]
        if not filled:
            continue
        periods = _header_periods(cells, filled)
        period_cols = sorted(periods)
        labels = [text(cells[i]) for i in filled if not period_cols or i < period_cols[0]]

        if len(period_cols) >= 2:
            # Several blocks can repeat the same periods (counts, then rates).
            # Keep only the first block.
            first, columns = period_cols[0], {}
            for i in period_cols:
                if periods[i] in columns.values():
                    break
                columns[i] = periods[i]
            current = Table(sheet, pending, labels[-1] if labels else "", list(columns.values()))
            tables.append(current)
            group, pending = None, []
            continue

        if len(period_cols) == 1 and period_cols[0] == filled[-1] and period_cols[0] >= 2:
            first = period_cols[0]
            corner = labels[-1] if labels else ""
            headers: list[list[str]] = []
            while index < len(rows):
                peek = rows[index]
                body = [peek[i] if i < len(peek) else "" for i in range(first, len(peek))]
                if any(not _blank(c) for c in body) and all(_blank(c) or _looks_like_value(c) for c in body):
                    break
                if all(_blank(c) for c in peek) or len(headers) == 3 or not any(not _blank(c) for c in body):
                    break
                corner = next((text(c) for c in reversed(peek[:first]) if not _blank(c)), corner)
                headers.append(peek)
                index += 1
            if not headers and not (index < len(rows) and first < len(rows[index]) and text(rows[index][first])):
                pending.extend(text(cells[i]) for i in filled)
                continue
            # With no header row beneath, the period column is the only measure.
            columns = {} if headers else {first: ("Number",)}
            width = max((len(h) for h in headers), default=0)
            carried = [""] * len(headers)
            for i in range(first, width):
                parts = []
                for depth, header in enumerate(headers):
                    cell = header[i] if i < len(header) else ""
                    if text(cell):
                        carried[depth] = "" if _blank(cell) else text(cell)
                    elif depth == len(headers) - 1:
                        carried[depth] = ""
                    parts.append(carried[depth])
                if parts[-1]:
                    columns[i] = tuple(p for p in parts if p)
            current = Table(sheet, pending, corner, list(columns.values()), period=periods[first])
            tables.append(current)
            group, pending = None, []
            continue

        has_values = current is not None and any(
            i < len(cells) and not _blank(cells[i]) for i in columns
        )
        present = [cells[i] for i in columns if i < len(cells) and not _blank(cells[i])]
        if has_values and 2 * sum(map(_looks_like_value, present)) < len(present):
            # Mostly text where numbers belong: a new header this reader does
            # not know. Stop here so its rows never join the previous table.
            # (One bad cell in a row of numbers is kept; reading it fails.)
            current, columns, first, group = None, {}, 0, None
            pending = [text(cells[i]) for i in filled]
            continue
        if not has_values:
            pending.extend(text(cells[i]) for i in filled if i < (first or len(cells)))
            continue
        assert current is not None
        left = [i for i in filled if i < first]
        if not left:
            # A value row with no label cannot be attributed to anything.
            raise WorkbookError(f"unlabelled values in {sheet!r}")
        if pending:
            group, pending = pending[-1], []
        if len(left) >= 2:
            group = text(cells[left[0]])
        elif left[0] < first - 1:
            group = None
        label = text(cells[left[-1]])
        if is_total(label):
            group = None
        current.rows.append(Row(group, label, cells[left[-1]], {
            key: (cells[i] if i < len(cells) else "") for i, key in columns.items()
        }))
    return [table for table in tables if table.rows]
