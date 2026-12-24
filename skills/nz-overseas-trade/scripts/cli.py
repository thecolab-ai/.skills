#!/usr/bin/env python3
"""New Zealand goods exports and imports by product (HS code) and country, from Stats NZ files."""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import urllib.parse
import zipfile
import zlib
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator

import unicodedata
from polite import CATALOGUE_TTL, FILE_TTL, SourceError, fetch
import nztime
from provenance import error_envelope, provenance, result_envelope

PAGE_URL = "https://www.stats.govt.nz/large-datasets/csv-files-for-download/overseas-merchandise-trade-datasets/"
FILE_HOST = "www3.stats.govt.nz"
PUBLISHER = "Stats NZ"
LICENCE = "CC BY 4.0 (https://www.stats.govt.nz/about-us/copyright/). Attribute Stats NZ."
MAX_UNZIPPED = 600_000_000
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
STALE_AFTER_MONTHS = 3
CONFIDENTIAL_CODE = "9809000000"

AVERAGE_NOTE = (
    "Average value is value divided by quantity at the New Zealand border, across every cut, grade and contract. "
    "It is not a farm-gate, saleyard, schedule or shelf price, and it moves when the product mix changes."
)
MISSING_NOTE = (
    "Stats NZ leaves out product codes that were confidential or not traded in a month, so a missing record is not a zero. "
    "Confidential items are pooled under code 9809000000."
)
VALUE_BASIS = {
    "exports": "NZD, free on board (FOB), exports plus re-exports, by country of destination",
    "imports": "NZD, cost, insurance and freight (CIF), by country of origin",
}
UNITS = {
    "BDU": "bone dry units", "CEN": "hundreds", "DOZ": "dozens", "DZN": "dozens", "GIG": "gigajoules", "GRM": "grams",
    "HBX": "hundreds of boxes", "HNK": "hanks", "KGM": "kilograms", "KTC": "kilograms of tobacco content",
    "LMS": "litres of motor spirit", "LPA": "litres of pure alcohol", "LTR": "litres", "MIL": "thousands",
    "MTK": "square metres", "MTQ": "cubic metres", "MTR": "metres", "NCL": "cells", "NMB": "items",
    "NMP": "packs", "NPR": "pairs", "NRL": "rolls", "TNE": "tonnes",
}
COLUMNS = {
    "month": {"month"},
    "code": {"hs", "harmonised_system_code"},
    "description": {"hs_desc", "harmonised_system_description"},
    "unit": {"uom", "unit_qty"},
    "country": {"country"},
    "status": {"status"},
}
FLOW_COLUMNS = {
    "exports": {"value": {"total_export_fob", "total_exports_nzd_fob"}, "quantity": {"total_export_qty", "total_exports_qty"}},
    "imports": {"value": {"cif", "imports_nzd_cif"}, "quantity": {"qty", "imports_qty"}},
}
COUNTRY_ALIASES = {
    "us": "United States of America", "usa": "United States of America", "united states": "United States of America",
    "america": "United States of America", "uk": "United Kingdom", "britain": "United Kingdom",
    "south korea": "Korea, Republic of", "vietnam": "Viet Nam", "turkey": "Turkiye", "uae": "United Arab Emirates",
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


@dataclass(frozen=True)
class Product:
    label: str
    flow: str
    prefixes: tuple[str, ...]
    include: str = ""  # description must match
    exclude: str = ""  # description must not match
    compare_words: bool = False

    def matches(self, code: str, description: str) -> bool:
        return (
            (not self.prefixes or code.startswith(self.prefixes))
            and (not self.include or bool(re.search(self.include, plain(description) if self.compare_words else description, re.I)))
            and not (self.exclude and re.search(self.exclude, description, re.I))
        )


# Lamb and mutton share headings; "sheep (excluding lamb)" in a description means not lamb.
NOT_LAMB = r"excluding lamb"
PRODUCTS = {
    "lamb": Product("Lamb, chilled and frozen, carcasses and cuts", "exports", ("0204",), r"\blamb\b", NOT_LAMB),
    "mutton": Product("Mutton, hogget and ram meat, chilled and frozen", "exports", ("0204",), r"of sheep, (hogget|mutton|ram)\b|" + NOT_LAMB),
    "beef": Product("Beef and veal, chilled and frozen", "exports", ("0201", "0202")),
    "beef-chilled": Product("Beef and veal, chilled", "exports", ("0201",)),
    "beef-frozen": Product("Beef and veal, frozen", "exports", ("0202",)),
    "venison": Product("Venison, chilled and frozen", "exports", ("020890",), r"\bvenison\b"),
    "dairy": Product("Milk, milk powder, butter, cheese and other dairy (HS 0401 to 0406)", "exports", ("0401", "0402", "0403", "0404", "0405", "0406")),
    "whole-milk-powder": Product("Whole milk powder and other milk powder over 1.5% fat", "exports", ("040221", "040229")),
    "skim-milk-powder": Product("Skim milk powder and other milk powder up to 1.5% fat", "exports", ("040210",)),
    "butter": Product("Butter", "exports", ("040510",)),
    "milk-fat": Product("Anhydrous milk fat and ghee", "exports", ("040590",), exclude=r"other than anhydrous"),
    "cheese": Product("Cheese and curd", "exports", ("0406",)),
    "wool": Product("Wool, greasy, scoured and carbonised", "exports", ("5101",)),
    "wool-greasy": Product("Greasy wool", "exports", ("510111", "510119")),
    "wool-scoured": Product("Scoured wool, not carbonised", "exports", ("510121", "510129")),
    "logs": Product("Logs and other wood in the rough", "exports", ("4403",)),
    "kiwifruit": Product("Kiwifruit, fresh", "exports", ("081050",)),
    "urea": Product("Urea fertiliser", "imports", ("310210",)),
    "dap": Product("Diammonium phosphate (DAP) fertiliser", "imports", ("310530",)),
    "potash": Product("Potassium chloride fertiliser", "imports", ("310420",)),
    "phosphate-rock": Product("Phosphate rock", "imports", ("2510",)),
    "palm-kernel": Product("Palm kernel and other palm nut residue", "imports", ("230660",)),
    "wheat": Product("Wheat, including codes declared as seed", "imports", ("1001",)),
    "maize": Product("Maize, including codes declared as seed", "imports", ("1005",)),
}
FARM_EXPORTS = [
    "lamb", "mutton", "beef-chilled", "beef-frozen", "venison", "whole-milk-powder", "skim-milk-powder",
    "butter", "milk-fat", "cheese", "wool-greasy", "wool-scoured", "logs",
]
FARM_INPUTS = ["urea", "dap", "potash", "phosphate-rock", "palm-kernel", "wheat", "maize"]


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SourceError(2, message, PAGE_URL)


@dataclass
class TradeFile:
    url: str
    year: int
    months: list[str]  # YYYY-MM the page says the file covers
    updated: str
    kind: str  # "year" and "month" files are by country; "port" files also split by port


@dataclass
class Cell:
    value: int = 0
    quantity: float = 0.0
    value_with_quantity: int = 0
    units: set[str] = field(default_factory=set)
    statuses: set[str] = field(default_factory=set)
    withheld: int = 0  # records whose value Stats NZ left blank
    disclosed: int = 0  # records with a value
    months: set[str] = field(default_factory=set)

    def add(self, other: "Cell") -> None:
        self.value += other.value
        self.quantity += other.quantity
        self.value_with_quantity += other.value_with_quantity
        self.units |= other.units
        self.statuses |= other.statuses
        self.months |= other.months
        self.withheld += other.withheld
        self.disclosed += other.disclosed


def text_of(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def parse_page(page: str) -> dict[str, list[TradeFile]]:
    """Read download links from the Stats NZ page, by flow. File names are never guessed."""
    embedded = re.search(r'<div id="pageViewData"[^>]*data-value="(.*?)"', page, re.S)
    try:
        blocks = json.loads(html.unescape(embedded.group(1)))["PageBlocks"] if embedded else []
        content = "\n".join(block.get("Content") or "" for block in blocks)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SourceError(6, "trade download page could not be read; its layout has changed", PAGE_URL) from exc
    files: dict[str, list[TradeFile]] = {flow: [] for flow in FLOW_COLUMNS}
    page_updated = re.search(r"updated (\d{1,2} [A-Z][a-z]+ \d{4})", text_of(content))
    for item in re.findall(r"<li>(.*?)</li>", content, re.S):
        month = re.search(r'href="([^"]*?/([A-Z][a-z]{2})_(\d{4})_(Exports|Imports)_HS10_by_Country\.csv)"', item)
        if month and month.group(2) in MONTHS:
            label = f"{month.group(3)}-{MONTHS.index(month.group(2)) + 1:02d}"
            url = urllib.parse.urljoin(PAGE_URL, month.group(1))
            updated = page_updated.group(1) if page_updated else ""
            files[month.group(4).lower()].append(TradeFile(url, int(month.group(3)), [label], updated, "month"))
            continue
        link = re.search(r'href="([^"]*?(\d{4})_HS10_by_Country_by_Port\.zip)"', item, re.I)
        span = re.match(r"January (\d{4}) to ([A-Z][a-z]+) (\d{4})", text_of(item))
        if not link or not span or not span.group(1) == span.group(3) == link.group(2) or span.group(2)[:3] not in MONTHS:
            continue
        last = MONTHS.index(span.group(2)[:3]) + 1
        stated = re.search(r"last updated (\d{1,2} [A-Z][a-z]+ \d{4})", text_of(item))
        year = int(link.group(2))
        for listed in files.values():
            listed.append(
                TradeFile(link.group(1), year, [f"{year}-{m:02d}" for m in range(1, last + 1)], stated.group(1) if stated else "", "port")
            )
    for row in re.findall(r"<tr>(.*?)</tr>", content, re.S):
        dated = re.search(r"\d{2}/\d{2}/\d{4}", text_of(row))
        for url, raw_year, flow in re.findall(r'href="([^"]*?(\d{4})_(Exports|Imports)_HS10_by_Country\.zip)"', row, re.I):
            year = int(raw_year)
            files[flow.lower()].append(
                TradeFile(url, year, [f"{year}-{m:02d}" for m in range(1, 13)], dated.group(0) if dated else "", "year")
            )
    if not all(files.values()):
        raise SourceError(6, "trade download page lists no files this skill recognises; its layout has changed", PAGE_URL)
    return files


def plan(files: list[TradeFile], months: list[str], needs_confidential: bool) -> list[tuple[TradeFile, set[str]]]:
    """Choose downloads that together cover the months, each month from one file only.

    The port file covers a whole part-year in one download, but leaves the value of confidential
    items blank. When those items count, use the monthly files, which state it, wherever there is one.
    """
    chosen = []
    for year in sorted({int(m[:4]) for m in months}):
        wanted = {m for m in months if m.startswith(f"{year}-")}
        whole = next((f for f in files if f.kind == "year" and f.year == year), None)
        monthly = {f.months[0]: f for f in files if f.kind == "month" and f.year == year}
        port = max((f for f in files if f.kind == "port" and f.year == year), key=lambda f: len(f.months), default=None)
        if whole:
            chosen.append((whole, wanted))
            continue
        in_port = wanted & set(port.months) if port else set()
        if needs_confidential or len(wanted) <= 2:
            in_port -= set(monthly)
        if in_port:
            chosen.append((port, in_port))
        chosen += [(monthly[m], {m}) for m in sorted(wanted - in_port) if m in monthly]
        absent = sorted(wanted - in_port - set(monthly))
        if absent:
            raise SourceError(6, f"Stats NZ lists no file covering {', '.join(absent)}, so a total for these months would be too low", PAGE_URL)
    return chosen


def load_files() -> dict[str, list[TradeFile]]:
    page = fetch(PAGE_URL, ttl=CATALOGUE_TTL, accept="text/html", expect_json=False, allowed_hosts=frozenset({"www.stats.govt.nz"}))
    return parse_page(page.body.decode("utf-8", "replace"))


def number(raw: str, url: str, *, whole: bool) -> float | int | None:
    text = raw.strip().replace(",", "")
    if not text:
        return None
    if not re.fullmatch(r"-?\d+(\.\d+)?", text):
        raise SourceError(6, f"trade file holds an unreadable number: {raw!r}", url)
    return int(text) if whole and "." not in text else float(text)


def column_positions(header: list[str], flow: str, url: str) -> dict[str, int]:
    names = [re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") for name in header]
    positions = {}
    for key, aliases in {**COLUMNS, **FLOW_COLUMNS[flow]}.items():
        found = [i for i, name in enumerate(names) if name in aliases]
        if len(found) != 1:
            raise SourceError(6, f"trade file columns have changed: no single {key!r} column in {header}", url)
        positions[key] = found[0]
    return positions


def open_tables(body: bytes, source: TradeFile, flow: str, months: set[str]) -> Iterator[tuple[str, Any]]:
    """Yield (file name, text stream) for a monthly CSV or the wanted CSVs in a zip."""
    if source.kind == "month":
        yield source.url.rsplit("/", 1)[-1], io.TextIOWrapper(io.BytesIO(body), encoding="utf-8-sig", newline="")
        return
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        members = [m for m in archive.infolist() if m.filename.lower().endswith(".csv")]
        if source.kind == "port":
            names = tuple(f"{MONTHS[int(m[5:]) - 1]}_{m[:4]}_{flow}_".lower() for m in months)
            members = [m for m in members if m.filename.rsplit("/", 1)[-1].lower().startswith(names)]
        if sum(m.file_size for m in members) > MAX_UNZIPPED:
            raise SourceError(7, "trade file is larger than this skill reads", source.url)
        for member in members:
            with archive.open(member) as raw:
                yield member.filename, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")


def read_rows(
    body: bytes, source: TradeFile, flow: str, months: set[str]
) -> Iterator[tuple[str, str, str, str, str, int | None, float | None, str]]:
    """Yield (month, code, description, unit, country, value, quantity, status) for the wanted months.

    The value is None only where Stats NZ withholds it on the confidential code.
    """
    seen: set[str] = set()
    try:
        for name, stream in open_tables(body, source, flow, months):
            reader = csv.reader(stream, strict=True)
            header = next(reader, [])
            at = column_positions(header, flow, source.url)
            for row in reader:
                if len(row) != len(header):
                    raise SourceError(6, f"trade file has a broken row in {name}", source.url)
                month = row[at["month"]].strip()
                if not re.fullmatch(r"\d{6}", month):
                    raise SourceError(6, f"trade file has an unreadable month: {month!r}", source.url)
                month = f"{month[:4]}-{month[4:]}"
                seen.add(month)
                if month not in months:
                    continue
                code = row[at["code"]].strip().zfill(10)
                value = number(row[at["value"]], source.url, whole=True)
                if value is None and code != CONFIDENTIAL_CODE:
                    raise SourceError(6, f"trade file has a blank value for {code} in {month}", source.url)
                yield (
                    month, code, row[at["description"]].strip(), row[at["unit"]].strip(), row[at["country"]].strip(),
                    None if value is None else int(value), number(row[at["quantity"]], source.url, whole=False), row[at["status"]].strip(),
                )
    except (UnicodeDecodeError, csv.Error, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        raise SourceError(6, f"trade file could not be read: {exc}", source.url) from exc
    missing = sorted(months - seen)
    if missing:
        raise SourceError(6, f"trade file has no rows for {', '.join(missing)}, though Stats NZ lists the file as covering them", source.url)


@dataclass
class Slice:
    """Selected rows, added up by product key, month, code and country."""

    cells: dict[tuple[str, str, str, str], Cell]
    codes: dict[str, dict[str, tuple[str, str]]]  # product key -> code -> (description, unit)
    countries: set[str]
    sources: list[dict[str, Any]]


def collect(files: dict[str, list[TradeFile]], flow: str, months: list[str], products: dict[str, Product]) -> Slice:
    out = Slice({}, defaultdict(dict), set(), [])
    chosen: dict[tuple[str, str], list[str]] = {}
    confidential = any(p.matches(CONFIDENTIAL_CODE, "Confidential items") for p in products.values())
    for source, wanted in plan(files[flow], months, confidential):
        host = "www.stats.govt.nz" if source.kind == "month" else FILE_HOST
        item = fetch(source.url, ttl=FILE_TTL, timeout=180, allowed_hosts=frozenset({host}))
        for month, code, description, unit, country, value, quantity, status in read_rows(item.body, source, flow, wanted):
            out.countries.add(country)
            keys = chosen.get((code, description))
            if keys is None:
                keys = chosen[code, description] = [k for k, p in products.items() if p.matches(code, description)]
            for key in keys:
                out.codes[key][code] = (description, unit)
                cell = out.cells.setdefault((key, month, code, country), Cell())
                cell.add(
                    Cell(
                        value or 0, float(quantity or 0), value if value and quantity else 0,
                        {unit} if unit else set(), {status}, int(value is None), int(value is not None), {month},
                    )
                )
        out.sources.append({"url": source.url, "updated": source.updated, "retrieved_at": item.retrieved_at, "months": len(wanted)})
    return out


def value_status(cell: Cell | None) -> str:
    """Whether the value is published. `status` only says whether the release is provisional or final."""
    if cell is None:
        return "no record"
    if not cell.withheld:
        return "published"
    return "partly withheld, too low" if cell.disclosed else "withheld"


def measures(cell: Cell | None) -> dict[str, Any]:
    if cell is None:
        return {
            "value_nzd": None, "quantity": None, "quantity_unit": None, "average_value_nzd_per_unit": None,
            "value_status": value_status(cell), "status": "No record: not traded, or confidential", "provisional": None,
        }
    unit = next(iter(cell.units)) if len(cell.units) == 1 else None
    # Quantities in different units cannot be added, and a mean over them means nothing.
    counted = bool(unit and cell.quantity > 0)
    out = {
        "value_nzd": cell.value if cell.disclosed else None,  # all withheld is unknown, not zero
        "value_status": value_status(cell),
        "quantity": (int(cell.quantity) if cell.quantity.is_integer() else round(cell.quantity, 3)) if counted else None,
        "quantity_unit": UNITS.get(unit, unit) if unit else ("mixed units" if cell.units else "none published"),
        "average_value_nzd_per_unit": round(cell.value_with_quantity / cell.quantity, 3) if counted else None,
        "status": " and ".join(sorted(cell.statuses)),
        "provisional": any(s.lower() != "final" for s in cell.statuses),
    }
    if len(cell.units) > 1:
        out["quantity_units"] = sorted({UNITS.get(u, u) for u in cell.units})
    if counted and cell.value_with_quantity != cell.value:
        out["value_without_quantity_nzd"] = cell.value - cell.value_with_quantity
    if cell.withheld:
        out["records_with_value_withheld"] = cell.withheld
    return out


def add_up(cells: Iterable[Cell]) -> Cell | None:
    total = None
    for cell in cells:
        total = total or Cell()
        total.add(cell)
    return total


def month_arg(raw: str) -> str:
    match = re.fullmatch(r"(\d{4})[-.]?(\d{2})", raw.strip())
    if not match or not 1 <= int(match.group(2)) <= 12:
        raise SourceError(2, f"month must be YYYY-MM, got {raw!r}", PAGE_URL)
    return f"{match.group(1)}-{match.group(2)}"


def choose_months(available: list[str], args: argparse.Namespace) -> list[str]:
    if args.year and (args.from_month or args.to_month or args.months):
        raise SourceError(2, "use --year, --from/--to or --months, not a mix", PAGE_URL)
    if args.months and args.from_month:
        raise SourceError(2, "use --months or --from, not both", PAGE_URL)
    if args.months is not None and args.months < 1:
        raise SourceError(2, "--months must be at least 1", PAGE_URL)
    start = f"{args.year}-01" if args.year else args.from_month
    end = f"{args.year}-12" if args.year else args.to_month or available[-1]
    bounds = f"files cover {available[0]} to {available[-1]}"
    if (start and (start > end or start < available[0] or start > available[-1])) or end < available[0] or (end > available[-1] and not args.year):
        raise SourceError(2, f"months are out of range; {bounds}", PAGE_URL)
    upto = [m for m in available if m <= end]
    if start:
        return [m for m in upto if m >= start]
    count = args.months or 1
    if count > len(upto):
        raise SourceError(2, f"only {len(upto)} months are available; {bounds}", PAGE_URL)
    return upto[-count:]


def months_for(files: dict[str, list[TradeFile]], flow: str) -> list[str]:
    """Every calendar month from the first listed to the last.

    A month the page lists no file for stays in, so plan() stops instead of leaving it out of a total.
    """
    listed = [m for source in files[flow] for m in source.months]
    first, last = (int(m[:4]) * 12 + int(m[5:]) - 1 for m in (min(listed), max(listed)))
    return [f"{n // 12}-{n % 12 + 1:02d}" for n in range(first, last + 1)]


def find_country(raw: str, known: set[str]) -> str:
    want = plain(COUNTRY_ALIASES.get(plain(raw), raw.strip()))
    near = [c for c in known if plain(c) == want] or sorted(c for c in known if want and want in plain(c))
    if len(near) == 1:
        return near[0]
    raise SourceError(2, f"{raw!r} matches several countries: {'; '.join(near[:10])}" if near else f"no trade records name a country {raw!r}", PAGE_URL)


def choose_product(args: argparse.Namespace) -> tuple[str, Product]:
    """Turn --product, --hs and --words into one product and its trade direction."""
    if args.product:
        if args.hs or args.words:
            raise SourceError(2, "use --product, or --hs and --words", PAGE_URL)
        preset = PRODUCTS.get(args.product)
        if preset is None:
            raise SourceError(2, f"no preset called {args.product!r}. Presets: {', '.join(PRODUCTS)}", PAGE_URL)
        return args.flow or preset.flow, preset
    if not args.flow:
        raise SourceError(2, "say which way with --flow exports or --flow imports", PAGE_URL)
    prefixes = []
    for raw in args.hs or []:
        code = re.sub(r"[.\s]", "", raw)
        if not re.fullmatch(r"\d{2}|\d{4}|\d{6}|\d{8}|\d{10}", code):
            raise SourceError(2, f"HS code must have 2, 4, 6, 8 or 10 digits, got {raw!r}", PAGE_URL)
        prefixes.append(code)
    words = plain(args.words).split()
    if args.words and not words:
        raise SourceError(2, "Supply nonblank words", PAGE_URL)
    label = " ".join(filter(None, ["HS " + ", ".join(prefixes) if prefixes else "", f"described with {args.words!r}" if words else ""]))
    include = "".join(rf"(?=.*\b{re.escape(w)})" for w in words)
    return args.flow, Product(label or "All goods", args.flow, tuple(prefixes), "^" + include if include else "", compare_words=True)


def not_out_yet(year: int | None, months: list[str]) -> dict[str, Any]:
    """The months of a requested calendar year that Stats NZ has not published."""
    return {"months_not_published": [f"{year}-{m:02d}" for m in range(int(months[-1][5:]) + 1, 13)] if year else []}


def months_missing(months: list[str], recorded: Iterable[str]) -> dict[str, list[str]]:
    """The months a row's total leaves out because Stats NZ has no record: not traded, or confidential."""
    recorded = set(recorded)
    return {"months_without_records": [m for m in months if m not in recorded]}


def build_meta(flow: str, months: list[str], available: list[str], found: Slice, cells: Iterable[Cell], **extra: Any) -> dict[str, Any]:
    newest = found.sources[-1]
    meta: dict[str, Any] = provenance(newest["url"], PUBLISHER, licence=LICENCE, latest_data=available[-1], retrieved_at=newest["retrieved_at"])
    meta.update(
        {
            "landing_page": PAGE_URL,
            "sources": found.sources,
            "flow": flow,
            "period": months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}",
            "currency": "NZD",
            "value_basis": VALUE_BASIS[flow],
            "seasonal_adjustment": "Not seasonally adjusted",
            "average_value_note": AVERAGE_NOTE,
            "missing_records_note": MISSING_NOTE,
            "provisional_note": "The newest three months are provisional. Each September Stats NZ reissues earlier files.",
            "complete": True,
            **extra,
        }
    )
    withheld = sum(cell.withheld for cell in cells)
    if withheld:
        meta["complete"] = False
        meta["withheld_note"] = f"Stats NZ withholds the value of {withheld} confidential records in this selection, so totals are too low."
    if meta.get("months_not_published") or meta.get("months_without_records") or meta.get("products_without_records"):
        meta["complete"] = False
    today = nztime.now().date()
    age = (today.year - int(available[-1][:4])) * 12 + today.month - int(available[-1][5:])
    if age > STALE_AFTER_MONTHS:
        meta["warning"] = f"The newest month Stats NZ lists is {available[-1]}, {age} months ago. Later data may exist elsewhere."
    return meta


def cmd_trade(args: argparse.Namespace) -> dict[str, Any]:
    if args.limit < 1:
        raise SourceError(2, "--limit must be at least 1", PAGE_URL)
    flow, product = choose_product(args)
    files = load_files()
    available = months_for(files, flow)
    months = choose_months(available, args)
    found = collect(files, flow, months, {"p": product})
    if not found.codes["p"]:
        raise SourceError(2, f"no {flow} records match {product.label}. The code may not exist, may not have been traded, or may be confidential", PAGE_URL)
    country = find_country(args.country, found.countries) if args.country else None
    cells = {key: cell for key, cell in found.cells.items() if country is None or key[3] == country}
    period = months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"
    base = {"flow": flow, "product": product.label, "country": country or "All countries", "period": period}

    groups: dict[str, list[Cell]] = defaultdict(list)
    index = {"month": 1, "code": 2, "country": 3}.get(args.by)
    held: dict[str, set[str]] = defaultdict(set)
    for key, cell in cells.items():
        groups[key[index] if index else period].append(cell)
        held[key[index] if index else period].add(key[1])
    rows = []
    if args.by in {"month", "total"}:
        for label in months if args.by == "month" else [period]:
            rows.append({**base, "period": label, **measures(add_up(groups.get(label, [])))})
    else:
        for label, members in groups.items():
            row = {**base, "country" if args.by == "country" else "hs_code": label}
            if args.by == "code":
                row["description"] = found.codes["p"][label][0]
            rows.append({**row, **measures(add_up(members)), **months_missing(months, held[label])})
        rows.sort(key=lambda row: (-(row["value_nzd"] or 0), row["value_nzd"] is None, row.get("hs_code") or row["country"]))
    kept = rows if args.by in {"month", "total"} else rows[: args.limit]
    recorded = {key[1] for key in cells}
    meta = build_meta(
        flow, months, available, found, cells.values(),
        product=product.label,
        country=country,
        hs_codes=sorted(found.codes["p"]) if len(found.codes["p"]) <= 60 else f"{len(found.codes['p'])} codes; narrow the search to list them",
        **months_missing(months, recorded),
        **not_out_yet(args.year, months),
        rows_found=len(rows),
        rows_returned=len(kept),
        total=measures(add_up(cells.values())),
    )
    meta["complete"] = meta["complete"] and len(kept) == len(rows) and not any(row.get("months_without_records") for row in rows)
    return result_envelope(kept, meta)


def cmd_farm(args: argparse.Namespace) -> dict[str, Any]:
    names = args.product or (FARM_INPUTS if args.inputs else FARM_EXPORTS)
    unknown = [n for n in names if n not in PRODUCTS]
    if unknown:
        raise SourceError(2, f"no preset called {', '.join(unknown)}. Presets: {', '.join(PRODUCTS)}", PAGE_URL)
    products = {name: PRODUCTS[name] for name in names}
    flows = {p.flow for p in products.values()}
    if len(flows) > 1:
        raise SourceError(2, "ask for farm exports and farm inputs separately", PAGE_URL)
    flow = flows.pop()
    files = load_files()
    available = months_for(files, flow)
    month = args.month or available[-1]
    before = f"{int(month[:4]) - 1}{month[4:]}"
    if month not in available or before not in available:
        raise SourceError(2, f"month must have a year-earlier month too; files cover {available[0]} to {available[-1]}", PAGE_URL)
    found = collect(files, flow, [before, month], products)
    recorded = {(key[0], key[1]) for key in found.cells}
    empty = [name for name in names if not {(name, before), (name, month)} <= recorded]
    rows = []
    for name in names:
        now, then = (
            measures(add_up(cell for key, cell in found.cells.items() if key[0] == name and key[1] == when)) for when in (month, before)
        )
        new, old = now["average_value_nzd_per_unit"], then["average_value_nzd_per_unit"]
        comparable = new is not None and old and now["quantity_unit"] == then["quantity_unit"]
        rows.append(
            {
                "product": name, "description": products[name].label, "flow": flow, "country": "All countries", "period": month, **now,
                "year_earlier": {"period": before, **then},
                "average_value_change_percent": round((new / old - 1) * 100, 1) if comparable else None,
            }
        )
    return result_envelope(rows, build_meta(flow, [before, month], available, found, found.cells.values(), period=month, products_without_records=empty))


def cmd_codes(args: argparse.Namespace) -> dict[str, Any]:
    if args.limit < 1:
        raise SourceError(2, "--limit must be at least 1", PAGE_URL)
    if not (args.product or args.hs or args.words):
        raise SourceError(2, "give --words, --hs or --product", PAGE_URL)
    flow, product = choose_product(args)
    files = load_files()
    available = months_for(files, flow)
    year = args.year or int(available[-1][:4])
    months = [m for m in available if m.startswith(f"{year}-")]
    if not months:
        raise SourceError(2, f"files cover {available[0]} to {available[-1]}", PAGE_URL)
    found = collect(files, flow, months, {"p": product})
    members: dict[str, list[Cell]] = defaultdict(list)
    held: dict[str, set[str]] = defaultdict(set)
    for (_, month, code, _), cell in found.cells.items():
        members[code].append(cell)
        held[code].add(month)
    totals = {code: add_up(cells) for code, cells in members.items()}
    rows = [
        {"hs_code": code, "description": description, "quantity_unit": UNITS.get(unit, unit) or "none published",
         "value_nzd": totals[code].value if totals[code].disclosed else None, "value_status": value_status(totals[code]),
         **months_missing(months, held[code])}
        for code, (description, unit) in sorted(found.codes["p"].items())
    ]
    meta = build_meta(
        flow, months, available, found, found.cells.values(), product=product.label, rows_found=len(rows), rows_returned=min(len(rows), args.limit), **not_out_yet(year, months)
    )
    meta["complete"] = meta["complete"] and len(rows) <= args.limit and not any(row["months_without_records"] for row in rows)
    return result_envelope(rows[: args.limit], meta)


def cmd_products(args: argparse.Namespace) -> dict[str, Any]:
    rows = [
        {"product": name, "description": p.label, "flow": p.flow, "hs_prefixes": list(p.prefixes),
         "description_must_match": p.include or None, "description_must_not_match": p.exclude or None}
        for name, p in PRODUCTS.items()
    ]
    return result_envelope(rows, {**provenance(PAGE_URL, PUBLISHER, licence=LICENCE), "note": "Definitions held in this skill. No data was downloaded."})


def show(measure: dict[str, Any]) -> str:
    if measure["value_nzd"] is None:
        held = measure.get("records_with_value_withheld")
        return f"value withheld by Stats NZ ({held} records) [{measure['status']}]" if held else measure["status"]
    parts = [f"NZ${measure['value_nzd']:,}"]
    if measure["quantity"] is not None:
        parts.append(f"{measure['quantity']:,} {measure['quantity_unit']}")
        unit = measure["quantity_unit"]
        each = unit[:-1] if unit.endswith("s") else "unit"
        parts.append(f"average NZ${measure['average_value_nzd_per_unit']:,.2f} per {each}")
    else:
        parts.append(f"quantity: {measure['quantity_unit']}")
    if measure.get("records_with_value_withheld"):
        parts[0] += f" (too low: {measure['records_with_value_withheld']} values withheld)"
    return "; ".join(parts) + f" [{measure['status']}]"


def render(payload: dict[str, Any], command: str) -> None:
    meta, rows = payload["meta"], payload["results"]
    if command == "products":
        for row in rows:
            print(f"{row['product']:<20}{row['flow']:<9}{row['description']} (HS {', '.join(row['hs_prefixes'])})")
        return
    print(f"New Zealand goods {meta['flow']}: {meta.get('product', 'farm products')}, {meta['period']}" + (f", {rows[0]['country']}" if command == "trade" and rows and meta["country"] else ""))
    for row in rows:
        gap = row.get("months_without_records")
        gap = f"  [no record in {', '.join(gap)}]" if gap else ""
        if command == "codes":
            print(f"{row['hs_code']}  {row['description']} [{row['quantity_unit']}] " + ("value withheld" if row["value_nzd"] is None else f"NZ${row['value_nzd']:,}" + (" (partly withheld, too low)" if row["value_status"].startswith("partly") else "")) + gap)
        elif command == "farm":
            change = row["average_value_change_percent"]
            print(f"{row['product']}: {show(row)}")
            print(f"    {row['year_earlier']['period']}: {show(row['year_earlier'])}" + (f"; average changed {change:+.1f}%" if change is not None else ""))
        else:
            label = row.get("hs_code") or (row["country"] if row["period"] == meta["period"] else row["period"])
            print(f"{label}: {show(row)}" + (f"  {row['description']}" if row.get("description") else "") + gap)
    if command == "trade":
        print(f"Total of all {meta['rows_found']} rows: {show(meta['total'])}")
    if meta.get("months_without_records"):
        print(f"No record in {', '.join(meta['months_without_records'])}: not traded, or confidential. The total leaves these months out.")
    if any(row.get("months_without_records") for row in rows):
        print("A month with no record was not traded, or is confidential. The value beside it leaves that month out.")
    if meta.get("months_not_published"):
        print(f"PART YEAR: Stats NZ has not published {', '.join(meta['months_not_published'])}.")
    if meta.get("withheld_note"):
        print(meta["withheld_note"])
    if meta.get("rows_returned", 0) < meta.get("rows_found", 0):
        print(f"Showing {meta['rows_returned']} of {meta['rows_found']}. Raise --limit for the rest.")
    print(f"Values: {meta['value_basis']}. {meta['seasonal_adjustment']}.")
    if command != "codes":
        print(meta["average_value_note"])
    print(meta["missing_records_note"])
    if meta.get("warning"):
        print(f"Warning: {meta['warning']}")
    print(f"Newest month: {meta['latest_data']}. Source: {PUBLISHER}, {LICENCE}")
    for source in meta["sources"]:
        print(f"{source['url']} (updated {source['updated']}, retrieved {source['retrieved_at']})")


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="New Zealand goods exports and imports by product and country (Stats NZ).")
    sub = parser.add_subparsers(dest="command", required=True)

    def nonempty(raw: str) -> str:
        if not raw.strip():
            raise argparse.ArgumentTypeError("give a non-empty value or omit the option")
        return raw.strip()

    def year(raw: str) -> int:
        if not re.fullmatch(r"[1-9][0-9]{3}", raw.strip()):
            raise argparse.ArgumentTypeError("expected a four-digit calendar year")
        return int(raw)

    def selection(command: argparse.ArgumentParser) -> None:
        command.add_argument("--product", type=nonempty, help="preset such as lamb, beef, dairy, wool, logs or urea; see products")
        command.add_argument("--hs", type=nonempty, action="append", help="HS code or prefix, 2 to 10 digits; repeat for more")
        command.add_argument("--words", type=nonempty, help="words the official description must contain")
        command.add_argument("--flow", choices=("exports", "imports"), help="trade direction; presets set it for you")

    trade = sub.add_parser("trade", help="value, quantity and average value by month, country or code")
    selection(trade)
    trade.add_argument("--country", type=nonempty, help="one country of destination (exports) or origin (imports)")
    trade.add_argument("--by", choices=("month", "country", "code", "total"), default="month", help="how to group rows")
    trade.add_argument("--months", type=int, help="number of newest months (default 1)")
    trade.add_argument("--from", type=month_arg, dest="from_month", help="first month, YYYY-MM, from 2015-01")
    trade.add_argument("--to", type=month_arg, dest="to_month", help="last month, YYYY-MM")
    trade.add_argument("--year", type=year, help="one calendar year")
    trade.add_argument("--limit", type=int, default=20, help="most rows for --by country or code")
    trade.set_defaults(func=cmd_trade)

    farm = sub.add_parser("farm", help="farm products in one month beside the same month a year earlier")
    farm.add_argument("--product", type=nonempty, action="append", help="one preset; repeat for more")
    farm.add_argument("--inputs", action="store_true", help="imported farm inputs such as urea and palm kernel")
    farm.add_argument("--month", type=month_arg, help="month, YYYY-MM (default newest)")
    farm.set_defaults(func=cmd_farm)

    codes = sub.add_parser("codes", help="find HS codes and what a preset includes")
    selection(codes)
    codes.add_argument("--year", type=year, help="calendar year (default newest)")
    codes.add_argument("--limit", type=int, default=50, help="most codes to list")
    codes.set_defaults(func=cmd_codes)

    products = sub.add_parser("products", help="list presets and their HS codes")
    products.set_defaults(func=cmd_products)
    for command in (trade, farm, codes, products):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        payload = args.func(args)
    except SourceError as exc:
        if "--json" in argv:
            meta = provenance(exc.source_url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(exc.code, exc.message, meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-overseas-trade: {exc.message}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        render(payload, args.command)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
