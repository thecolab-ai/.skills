"""Read Inland Revenue's individual income distribution workbook without third-party packages.

Tables are found by their headings, not by cell address, so a release with another year added still reads.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_PART = 40 * 1024 * 1024
MEASURES = ("Number of People", "Taxable Income ($M)", "Tax on Taxable Income ($M)")


class Changed(ValueError):
    pass


def squash(value) -> str:
    return " ".join(str(value or "").split())


def column(ref: str) -> int:
    number = 0
    for char in ref:
        number = number * 26 + ord(char) - 64
    return number


class Workbook:
    def __init__(self, body: bytes):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(body))
            self.strings = ["".join(t.text or "" for t in item.iter(NS + "t")) for item in self.part("xl/sharedStrings.xml").iter(NS + "si")]
            links = {r.get("Id"): r.get("Target") for r in self.part("xl/_rels/workbook.xml.rels")}
            self.sheets = {s.get("name"): "xl/" + links[s.get(REL)].removeprefix("/xl/") for s in self.part("xl/workbook.xml").iter(NS + "sheet")}
        except (zipfile.BadZipFile, KeyError, ET.ParseError, zlib.error) as exc:
            raise Changed(f"the download is not a readable Excel workbook ({type(exc).__name__})") from None

    def part(self, name: str) -> ET.Element:
        if self.zip.getinfo(name).file_size > MAX_PART:
            raise Changed(f"{name} is too large to read safely")
        return ET.fromstring(self.zip.read(name))

    def sheet(self, wanted: str) -> dict[int, dict[int, str]]:
        """{row: {column number: text}} for the first sheet whose name starts as given."""
        path = next((path for name, path in self.sheets.items() if name.casefold().startswith(wanted.casefold())), None)
        if path is None:
            raise Changed(f"the workbook has no sheet named {wanted!r}")
        rows: dict[int, dict[int, str]] = {}
        for cell in self.part(path).iter(NS + "c"):
            value, ref = cell.find(NS + "v"), re.fullmatch(r"([A-Z]+)(\d+)", cell.get("r", ""))
            if value is None or value.text is None or not ref:
                continue
            text = self.strings[int(value.text)] if cell.get("t") == "s" else value.text
            if squash(text):
                rows.setdefault(int(ref[2]), {})[column(ref[1])] = squash(text)
        return rows

    def notes(self) -> str:
        """Text boxes hold the release notes."""
        text = []
        for name in self.zip.namelist():
            if re.fullmatch(r"xl/drawings/drawing\d+\.xml", name):
                text.append("".join(node.text or "" for node in self.part(name).iter() if node.tag.endswith("}t")))
        return " ".join(text)


def number(text: str | None, whole: bool = False):
    if text is None:
        return None
    value = float(text)
    return round(value) if whole else round(value, 6)


def bounds(label: str) -> tuple[float, float | None] | None:
    """Lowest and highest income of a band. The highest is None for the open-ended last band."""
    if label.casefold() == "nil":
        return 0, 0
    amounts = [float(n.replace(",", "")) for n in re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", label)]
    if len(amounts) == 2 and amounts[0] < amounts[1]:
        return amounts[0], amounts[1]
    if len(amounts) == 1 and re.search(r"\bover\b", label, re.I):
        return amounts[0], None
    return None


def years(rows: dict[int, dict[int, str]]) -> list[dict]:
    """Every (year, kind) table on the income sheet, with where its labels and figures are."""
    head = next((r for r in sorted(rows) if rows[r].get(1) == "Taxable Income"), None)
    if head is None:
        raise Changed("the income table heading was not found")
    labels = [c for c, text in rows[head].items() if text == "Taxable Income"]
    found = []
    for col, text in sorted(rows.get(head - 1, {}).items()):
        if not re.fullmatch(r"20\d\d", text):
            continue
        if tuple(rows[head].get(col + i) for i in range(3)) != MEASURES:
            raise Changed(f"the {text} columns no longer hold people, income and tax")
        label = max((c for c in labels if c < col), default=None)
        kind = "grouped" if "5000" in rows.get(head + 1, {}).get(label, "").replace(",", "") else "detailed"
        found.append({"year": int(text), "kind": kind, "label": label, "col": col, "first": head + 1})
    if not found:
        raise Changed("the income table has no year columns")
    return found


def table(rows, place: dict) -> tuple[list[dict], dict, list[dict]]:
    """(bands, total, unreadable rows) for one year."""
    bands, skipped = [], []
    for r in range(place["first"], max(rows) + 1):
        label = rows.get(r, {}).get(place["label"])
        if not label:
            continue
        cells = [rows[r].get(place["col"] + i) for i in range(3)]
        try:
            record = {"people": number(cells[0], True), "taxable_income_nzd_million": number(cells[1]), "tax_nzd_million": number(cells[2])}
        except ValueError:
            skipped.append({"band": label, "reason": "a figure is not a number"})
            continue
        if label.casefold() == "total":
            if record["people"] is None:
                raise Changed(f"the {place['year']} total is missing")
            if not bands:
                raise Changed(f"the {place['year']} table has no income bands")
            return bands, record, skipped
        limits = bounds(label)
        if limits is None:
            if any(cells):
                skipped.append({"band": label, "reason": "the band's limits could not be read"})
            continue  # a sub-heading such as "bands to $300,000"
        if None in record.values():
            skipped.append({"band": label, "reason": "a figure is missing"})
            continue
        bands.append({"band": label, "_low": limits[0], "_high": limits[1], **record})
    raise Changed(f"the {place['year']} table has no total row, so it may be cut short")


def choose(bands: list[dict], income=None, low=None, high=None) -> list[dict]:
    """Bands holding one income, or overlapping a range. Labels such as "$50,000 - $51,000" repeat an edge."""
    ordered = sorted(bands, key=lambda b: float("inf") if b["_high"] is None else b["_high"])
    if income is not None:
        return next(([b] for b in ordered if b["_high"] is None or income <= b["_high"]), [])
    return [b for b in ordered if (high is None or b["_low"] <= high) and (low is None or b["_high"] is None or b["_high"] >= low)]


def section(rows, heading: str, wanted: tuple[str, ...], year_row: int) -> tuple[int, int, dict[int, int]]:
    """(row, label column, {year: first column}) of a smaller table under the main one."""
    for r in sorted(rows):
        for col, text in rows[r].items():
            if text == heading:
                places = {int(t): c for c, t in rows.get(r + year_row, {}).items() if re.fullmatch(r"20\d\d", t) and c > col}
                titles = rows[r + 1 + year_row] if year_row == 0 else rows[r]
                if places and all(titles.get(c + i) == want for c in places.values() for i, want in enumerate(wanted)):
                    return r, col, places
    raise Changed(f"the {heading!r} table was not found")


BOUNDARY = ("Income at upper boundary ($)", *MEASURES[1:])


def percentiles(rows) -> dict[int, list[dict]]:
    output: dict[int, list[dict]] = {}
    for heading, kind, size in (("Decile*", "decile", 10), ("Top 10%**", "percentile", 1)):
        start, label, places = section(rows, heading, BOUNDARY, 0)
        for year, col in places.items():
            count = 0
            for r in range(start + 2, start + 18):
                name = rows.get(r, {}).get(label, "")
                if not re.fullmatch(r"\d+", name):
                    if count:
                        break
                    continue
                count += 1
                edge = number(rows[r].get(col), True)
                output.setdefault(year, []).append({
                    "group": f"{kind} {name}", "population_share_percent": size, "highest_income_in_group_nzd": edge,
                    "taxable_income_nzd_million": number(rows[r].get(col + 1)), "tax_nzd_million": number(rows[r].get(col + 2))})
            if count != 10:
                raise Changed(f"the {kind} table for {year} has {count} rows, not 10")
    return output


def ages(rows) -> dict[int, list[dict]]:
    start, label, places = section(rows, "Age Bands", MEASURES, -1)
    output = {}
    for year, col in places.items():
        output[year] = []
        for r in range(start + 1, start + 30):
            name = rows.get(r, {}).get(label)
            if name:
                output[year].append({"age": name, "people": number(rows[r].get(col), True),
                                     "taxable_income_nzd_million": number(rows[r].get(col + 1)), "tax_nzd_million": number(rows[r].get(col + 2))})
            if name == "Total":
                break
        else:
            raise Changed(f"the age table for {year} has no total row")
    return output


def age_bands(rows, grouped: bool) -> tuple[int, list[str], list[dict], list[dict]]:
    """(year, ages, bands with people by age, unreadable rows) from the age and income sheet."""
    year = re.match(r"(20\d\d) income distribution by age band", rows.get(1, {}).get(1, ""))
    head = next((r for r in sorted(rows) if rows[r].get(1) == "Taxable Income"), None)
    if not year or head is None:
        raise Changed("the age and income sheet has a new layout")
    labels = [c for c, text in sorted(rows[head].items()) if text == "Taxable Income"]
    if len(labels) != 2:
        raise Changed("the age and income sheet no longer has a detailed and a grouped table")
    label = labels[1 if grouped else 0]
    end = labels[1] if not grouped else max(rows[head]) + 1
    columns = {c: t for c, t in sorted(rows[head].items()) if label < c < end}
    bands, skipped = [], []
    for r in range(head + 1, max(rows) + 1):
        name = rows.get(r, {}).get(label)
        if not name and rows.get(r, {}).get(labels[0]) == "nil":
            name = "nil"  # the grouped table leaves this one label out
        if not name or not any(c in rows[r] for c in columns):
            continue
        limits = (None, None) if name.casefold() == "all" else bounds(name)
        try:
            people = {age: number(rows[r][c], True) for c, age in columns.items()}
        except (KeyError, ValueError):
            limits = None
        if limits is None:
            skipped.append({"band": name, "reason": "the band or a figure could not be read"})
            continue
        if name.casefold() == "all":
            return int(year[1]), list(columns.values()), [*bands, {"band": "All", "_low": None, "_high": None, "people_by_age": people}], skipped
        bands.append({"band": name, "_low": limits[0], "_high": limits[1], "people_by_age": people})
    raise Changed("the age and income sheet has no 'All' row, so it may be cut short")
