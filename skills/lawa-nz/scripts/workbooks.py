#!/usr/bin/env python3
"""LAWA's published data workbooks: find the current file, read it, answer from it.

The first use of each dataset downloads its Excel file (1.5 to 20 MB) and keeps a
small local copy. Later uses only check LAWA's download page for a newer file.
"""
from __future__ import annotations

import codecs
import datetime as dt
import html
import math
import os
import pathlib
import re
import sqlite3
import tempfile
import unicodedata
import zipfile
import zlib
from typing import Any, Iterator

import nzfetch

SITE = "https://www.lawa.org.nz"
DOWNLOAD_PAGE = SITE + "/download-data"
HOSTS = ("www.lawa.org.nz",)
PUBLISHER = "Land, Air, Water Aotearoa (LAWA) and its partner councils"
LICENCE = "CC BY 4.0 except where a row says otherwise; credit LAWA and the council named in 'agency'"
MAX_SHEET_BYTES = 600 * 1024 * 1024
NOT_STATED = {"", "na", "n/a", "none", "not stated", "unstated", "no"}
NOT_CALCULATED = -99  # LAWA's marker for a Trophic Level Index it did not work out

# For each dataset: how to spot its file, then sheet -> output column -> source header.
# Only the columns named here are ever read, stored or shown.
DATASETS: dict[str, dict[str, Any]] = {
    "air": {
        "file": r"air-quality",
        "sheets": {
            "samples": (r"monitoring dataset", {
                "region": "Region", "agency": "Agency", "town": "Town", "site": "Site Name", "site_id": "LAWA Site ID",
                "latitude": "Latitude", "longitude": "Longitude", "site_type": "Site Type", "indicator": "Indicator",
                "sampled": "Sample Date", "value": "Concentration (µg/m3)"}),
            "trends": (r"ten-year trends", {
                "region": "Region", "agency": "Agency", "town": "Town", "site": "Site Name", "site_id": "Lawa ID",
                "indicator": "Indicator", "to_year": r"re:10-year trend date", "trend": "10-Year Trend Result"}),
        },
        "note": "Daily averages. LAWA says many sites were chosen because air was thought to be poor there, so they do not represent the whole town, region or country.",
    },
    "lakes": {
        "file": r"lake-quality",
        "sheets": {
            "samples": (r"monitoringdataset", {
                "region": "Region", "agency": "Agency", "site": "SiteID", "site_id": "LawaSiteID", "latitude": "Latitude",
                "longitude": "Longitude", "indicator": "Indicator", "sampled": "SampleDateTime", "time_zone": "Timezone",
                "censor": "Censor_Symbol", "value": "Value", "units": "Units", "licence": "DataLicensing"}),
            "state": (r"state", {
                "site_id": "LawaSiteID", "to_year": "hYear", "indicator": "Indicator", "attribute": "Attribute",
                "units": "Units", "band": "AttributeBand", "median": "Median"}),
            "trends": (r"trend", {
                "site_id": "LawaSiteID", "indicator": "Indicator", "period_years": "TrendPeriod_years", "trend": "TrendDescription"}),
            "tli": (r"tli", {"lake": "Lake", "site_id": "LawaSiteID", "year": "TLI_hYear", "score": "TLI_Score"}),
        },
        "note": "State, trend and Trophic Level Index use data to the water year ending June of the year shown. A higher Trophic Level Index means more nutrients and algae.",
    },
    "groundwater": {
        "file": r"groundwater-quality",
        # The source's SiteID and CouncilSiteID can name the landowner or give a street address. Never read them.
        "sheets": {
            "samples": (r"monitoringdata", {
                "region": "Region", "agency": "Agency", "zone": "GroundwaterQualityZone", "site_id": "LAWASiteID",
                "latitude": "Latitude", "longitude": "Longitude", "indicator": "Indicator", "sampled": "SampleDateTime",
                "value": "Value", "units": "Units", "licence": "DataLicensing"}),
            "state": (r"state", {"site_id": "LAWASiteID", "indicator": "Indicator", "units": "Units", "median": "State"}),
            "trends": (r"trend", {
                "site_id": "LawaSiteID", "indicator": "Indicator", "period_years": "TrendPeriod", "trend": "Trend Description"}),
        },
        "note": "Monitoring bores only; this is not a test of any household supply. Council site names are left out because some name the landowner, and positions are rounded to about 1 km. LAWA says sample times may be NZDT, NZST or UTC and does not mark which.",
    },
    "estuaries": {
        "file": r"estuary-health",
        "sheets": {
            "samples": (r"data$", {
                "region": "Region", "agency": "Agency", "estuary": "Estuary name", "site": "Site name", "site_id": "LAWA Site ID",
                "latitude": "Latitude", "longitude": "Longitude", "indicator": "Indicator", "sampled": "Date sampled",
                "value": "Indicator value", "units": "Units"}),
        },
        "note": "LAWA leaves some Canterbury results, including the Avon-Heathcote Estuary/Ihutai, out of this file because of licensing; ask Christchurch City Council.",
    },
    "swim-history": {
        "file": r"recreational-water-quality",
        "sheets": {
            "samples": (r"monitoringdata", {
                "region": "Region", "agency": "Agency", "site": "SiteID", "site_id": "LAWASiteID", "water": "Site Type",
                "latitude": "Latitude", "longitude": "Longitude", "indicator": "Indicator", "units": "IndicatorUnit",
                "sampled": "SampleDate", "censor": "Censor_Symbol", "value": "Value", "result": "SwimmingIconResult",
                "result_text": "SwimGuidelinesDescription", "sample_type": "SampleType", "licence": "Data Licensing"}),
        },
        "note": "Past test results, not today's conditions. Auckland Council data are not in this file (see Safeswim). For current advice use `swim-sites` or https://www.lawa.org.nz/explore-data/swimming",
    },
}


class WorkbookError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


def fold(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


# --- Excel reading ----------------------------------------------------------

_CELL = re.compile(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
_TEXT = re.compile(r"<t(?: [^>]*)?>(.*?)</t>", re.S)
_VALUE = re.compile(r"<v(?: [^>]*)?>(.*?)</v>", re.S)


def _column(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number - 1


def _read(book: zipfile.ZipFile, name: str) -> str:
    return book.read(name).decode("utf-8")


def sheet_paths(book: zipfile.ZipFile) -> dict[str, str]:
    rels = {}
    for tag in re.findall(r"<Relationship\b[^>]*>", _read(book, "xl/_rels/workbook.xml.rels")):
        rels[re.search(r'\bId="([^"]+)"', tag).group(1)] = re.search(r'\bTarget="([^"]+)"', tag).group(1)
    out = {}
    for tag in re.findall(r"<sheet\b[^>]*>", _read(book, "xl/workbook.xml")):
        name = html.unescape(re.search(r'\bname="([^"]*)"', tag).group(1)).strip()
        target = rels[re.search(r'\br:id="([^"]+)"', tag).group(1)].lstrip("/")
        out[name] = target if target.startswith("xl/") else "xl/" + target
    return out


def iter_rows(book: zipfile.ZipFile, path: str, strings: list[str]) -> Iterator[dict[int, str]]:
    """Yield {column number: text} for each row. Cells the pattern misses are an error."""
    if book.getinfo(path).file_size > MAX_SHEET_BYTES:
        raise WorkbookError(f"{path} is larger than this tool will read", 6)
    pending = ""
    with book.open(path) as raw:
        decoder = codecs.getincrementaldecoder("utf-8")()
        while True:
            chunk = raw.read(4 * 1024 * 1024)
            pending += decoder.decode(chunk, final=not chunk)
            pieces = pending.split("</row>")
            pending = pieces.pop()
            for piece in pieces:
                start = piece.find("<row")
                body = piece[start:]
                row: dict[int, str] = {}
                seen = 0
                for letters, attributes, content in _CELL.findall(body):
                    seen += 1
                    if not content:
                        continue
                    if 't="inlineStr"' in attributes:
                        row[_column(letters)] = html.unescape("".join(_TEXT.findall(content)))
                        continue
                    value = _VALUE.search(content)
                    if value:
                        text = value.group(1)
                        row[_column(letters)] = strings[int(text)] if 't="s"' in attributes else html.unescape(text)
                if seen != body.count("<c "):
                    raise WorkbookError(f"{path} has cells this tool cannot read", 6)
                yield row
            if not chunk:
                return


def read_sheet(book: zipfile.ZipFile, path: str, strings: list[str], columns: dict[str, str]) -> Iterator[list[str | None]]:
    rows = iter_rows(book, path, strings)
    header = {fold(text): number for number, text in next(rows, {}).items()}
    positions = []
    for source in columns.values():
        if source.startswith("re:"):
            found = [number for text, number in header.items() if text.startswith(fold(source[3:]))]
        else:
            found = [header[fold(source)]] if fold(source) in header else []
        if len(found) != 1:
            raise WorkbookError(f"LAWA changed its file: column {source!r} is missing", 6)
        positions.append(found[0])
    for row in rows:
        if row:
            yield [(row.get(position) or "").strip() or None for position in positions]


# --- fetching and the local copy --------------------------------------------

def _fetch(url: str, accept: str) -> bytes:
    try:
        return nzfetch.fetch_bytes(url, accept=accept, timeout=60, expect_json=False, allowed_hosts=HOSTS)[0]
    except nzfetch.Blocked as exc:
        raise WorkbookError(f"network error: LAWA refused this network, which it often does outside New Zealand: {exc}", 4) from exc
    except nzfetch.FetchError as exc:
        raise WorkbookError(f"network error: LAWA download failed: {exc}", 5) from exc


def current_file(dataset: str, page: str) -> str:
    """File names change with every release, so read the link from the page each time."""
    links = {html.unescape(link) for link in re.findall(r'href="(/media/[^"]+\.xlsx)"', page, re.I)}
    found = [link for link in links if re.search(DATASETS[dataset]["file"], link.rsplit("/", 1)[-1], re.I)]
    if len(found) != 1:
        raise WorkbookError(f"expected one {dataset} file on LAWA's download page, found {len(found)}", 6)
    return SITE + found[0]


def cache_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "thecolab-lawa-nz"


def build(dataset: str, workbook: pathlib.Path, target: pathlib.Path, url: str, retrieved_at: str) -> None:
    with zipfile.ZipFile(workbook) as book, sqlite3.connect(target) as db:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in book.namelist():
            text = re.sub(r"<si\s*/>", "<si></si>", _read(book, "xl/sharedStrings.xml"))
            strings = [html.unescape("".join(_TEXT.findall(item))) for item in re.findall(r"<si>(.*?)</si>", text, re.S)]
        paths = sheet_paths(book)
        for table, (pattern, columns) in DATASETS[dataset]["sheets"].items():
            found = [path for name, path in paths.items() if re.match(pattern, name, re.I)]
            if len(found) != 1:
                raise WorkbookError(f"LAWA changed its {dataset} file: expected one {pattern!r} sheet, found {len(found)}", 6)
            db.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
            cursor = db.executemany(
                f"INSERT INTO {table} VALUES ({', '.join('?' * len(columns))})", read_sheet(book, found[0], strings, columns)
            )
            if cursor.rowcount < 1:
                raise WorkbookError(f"LAWA's {dataset} file has an empty {table} sheet", 6)
        db.execute("CREATE INDEX samples_site ON samples (site_id)")
        db.execute("CREATE TABLE about (url, retrieved_at)")
        db.execute("INSERT INTO about VALUES (?, ?)", (url, retrieved_at))
    db.close()


def open_dataset(dataset: str, again: bool = False) -> sqlite3.Connection:
    """The saved copy of LAWA's current file, downloading it if there is none, or if asked to do it again."""
    url = current_file(dataset, _fetch(DOWNLOAD_PAGE, "text/html").decode("utf-8", "replace"))
    folder = cache_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkbookError(f"cannot use the cache folder {folder}: {exc}", 5) from exc
    key = re.sub(r"[^A-Za-z0-9.-]+", "_", url.split("/media/")[1])
    target = folder / f"{dataset}__{key}.v3.sqlite"
    try:
        saved = target.exists() and not again
    except OSError as exc:  # the folder is there but can't be searched
        raise WorkbookError(f"cannot use the cache folder {folder}: {exc}", 5) from exc
    if not saved:
        body = _fetch(url, "*/*")
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        try:
            with tempfile.TemporaryDirectory(dir=folder) as work:
                workbook, partial = pathlib.Path(work) / "file.xlsx", pathlib.Path(work) / "file.sqlite"
                workbook.write_bytes(body)
                try:
                    build(dataset, workbook, partial, url, now)
                except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, KeyError, AttributeError, IndexError, UnicodeDecodeError) as exc:
                    raise WorkbookError(f"LAWA's {dataset} file could not be read: {type(exc).__name__}: {exc}", 6) from exc
                # Older editions stay: another run may be about to open one, and LAWA publishes only a few a year.
                partial.replace(target)
        except (OSError, sqlite3.DatabaseError) as exc:
            raise WorkbookError(f"LAWA's {dataset} file could not be saved in {folder}: {exc}. Free some space, or set XDG_CACHE_HOME to another folder", 5) from exc
    try:
        db = sqlite3.connect(f"{target.absolute().as_uri()}?mode=ro", uri=True)  # never creates an empty file
    except sqlite3.OperationalError as exc:
        raise WorkbookError(f"the saved copy of LAWA's {dataset} file could not be opened; run the command again: {exc}", 5) from exc
    db.row_factory = sqlite3.Row
    return db


# --- values -----------------------------------------------------------------

def when(serial: Any, with_time: bool = False) -> str:
    """Excel stores dates as days since 1899-12-30."""
    try:
        moment = dt.datetime(1899, 12, 30) + dt.timedelta(seconds=round(float(serial) * 86400))
    except (TypeError, ValueError, OverflowError) as exc:
        raise WorkbookError(f"LAWA sample date is not readable: {serial!r}", 6) from exc
    if not 1990 <= moment.year <= dt.date.today().year + 1:
        raise WorkbookError(f"LAWA sample date is out of range: {moment.date()}", 6)
    return moment.isoformat(timespec="minutes") if with_time else moment.date().isoformat()


def number(value: Any) -> float | None:
    try:
        figure = round(float(value), 9)
    except (TypeError, ValueError):
        return None
    return figure if math.isfinite(figure) else None


def whole(value: Any) -> int | None:
    """A year or a number of years, or None when the file leaves it blank. Anything else is an error, not a blank."""
    if str(value or "").strip().casefold() in ("", "na", "n/a"):
        return None
    figure = number(value)
    if figure is None or figure != int(figure) or figure < 1:
        raise WorkbookError(f"LAWA's file has a year or period this tool cannot read: {value!r}", 6)
    return int(figure)


def stated(value: Any) -> Any:
    return None if str(value or "").strip().casefold() in NOT_STATED else value


def plain(value: float) -> str:
    text = f"{value:.9f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def reading(row: sqlite3.Row) -> dict[str, Any]:
    """Keep '<' and '>' with the number: '<0.002' means below what the lab can measure."""
    raw = str(row["value"] or "").strip()
    symbol = str(row["censor"] or "").strip() if "censor" in row.keys() else ""
    if raw[:1] in "<>" and raw:
        symbol, raw = raw[0], raw[1:].strip()
    value = number(raw)
    symbol = symbol if symbol in ("<", ">") else ""
    text = raw if value is None else plain(value)
    if value is None and not symbol:  # such as NA, * or NaN: say so, or it reads as a measurement
        text = f"no figure ({raw})" if raw else ""
    return {"value": (symbol + text) or "not stated", "number": value, "limit": {"<": "below", ">": "above"}.get(symbol)}


def no_figure(item: dict[str, Any]) -> bool:
    """The source gives neither a number nor a limit such as '<ALD'."""
    return item["number"] is None and item["limit"] is None


def sample(row: sqlite3.Row, dataset: str) -> dict[str, Any]:
    keys = row.keys()
    record = {
        "indicator": row["indicator"],
        "sampled": when(row["sampled"], with_time=dataset in ("lakes", "groundwater")),
        **reading(row),
        "units": "µg/m³" if dataset == "air" else stated(row["units"]),
    }
    if no_figure(record):
        record["units"] = None
    if dataset == "lakes":
        record["time_zone"] = row["time_zone"]
    if "result" in keys:
        record |= {"result": row["result"], "result_text": row["result_text"], "sample_type": row["sample_type"]}
    return record


# --- answering --------------------------------------------------------------

def _region(db: sqlite3.Connection, dataset: str, wanted: str) -> set[str]:
    tables = ("samples", "trends") if dataset == "air" else ("samples",)
    regions = sorted({row[0] for table in tables for row in db.execute(f"SELECT DISTINCT region FROM {table}") if row[0]})
    found = {region for region in regions if fold(region) == fold(wanted)}
    if not found:
        note = f" {DATASETS[dataset]['note']}" if dataset in ("swim-history", "estuaries") else ""
        raise WorkbookError(f"LAWA's {dataset} file has no region {wanted!r}; it has: {', '.join(regions)}.{note}", 2)
    return found


def _named(dataset: str) -> list[str]:
    return [c for c in ("site", "town", "estuary", "zone") if c in DATASETS[dataset]["sheets"]["samples"][1]]


def _name(site: dict[str, Any]) -> str:
    return " / ".join(str(site[c]) for c in ("estuary", "town", "site", "zone") if site.get(c)) or site["site_id"]


def _sites(db: sqlite3.Connection, dataset: str, args: Any) -> list[dict[str, Any]]:
    """One entry for each name a site id has in the file: LAWA files some ids under two estuaries or towns."""
    named = _named(dataset)
    extra = [c for c in ("site_type", "water") if c in DATASETS[dataset]["sheets"]["samples"][1]]
    fields = ["site_id", "region", "agency", *named, "latitude", "longitude", *extra]
    sites: dict[tuple[Any, ...], dict[str, Any]] = {}
    # Newest first, so a site whose position or type was changed shows the current one.
    for row in db.execute(f"SELECT {', '.join(fields)} FROM samples GROUP BY {', '.join(fields)} ORDER BY MAX(CAST(sampled AS REAL)) DESC"):
        if not row["site_id"]:
            raise WorkbookError(f"LAWA's {dataset} file has rows without a site id", 6)
        sites.setdefault((row["site_id"], row["region"], *(row[c] for c in named)), dict(row))
    if dataset == "air":  # a site can be on the trend sheet alone, which gives no position or type
        sampled = {site["site_id"] for site in sites.values()}
        for row in db.execute("SELECT * FROM trends ORDER BY CAST(to_year AS REAL) DESC"):
            if not row["site_id"]:
                raise WorkbookError("LAWA's air file has trends without a site id", 6)
            if row["site_id"] not in sampled:
                sampled.add(row["site_id"])
                sites[row["site_id"],] = {c: row[c] if c in row.keys() else None for c in fields}
    names: dict[str, list[str]] = {}
    for site in sites.values():
        names.setdefault(site["site_id"], []).append(f"{_name(site)}, {site['region']}")
    chosen = list(sites.values())
    for site in chosen:
        own = f"{_name(site)}, {site['region']}"
        others = sorted(name for name in names[site["site_id"]] if name != own)
        if others:
            site["also_listed_as"] = others
    if args.region:
        regions = _region(db, dataset, args.region)
        chosen = [site for site in chosen if site["region"] in regions]
    if args.site:
        tokens = fold(args.site).split()
        chosen = [
            site for site in chosen
            if fold(site["site_id"]) == fold(args.site) or all(t in fold(" ".join(str(site[c] or "") for c in named)).split() for t in tokens)
        ] or [
            site for site in chosen if tokens and all(t in fold(" ".join(str(site[c] or "") for c in named)) for t in tokens)
        ]
        if not chosen:
            raise WorkbookError(f"no site in LAWA's {dataset} file matches {args.site!r}. Use --region to list sites. {DATASETS[dataset]['note']}", 2)
    digits = 2 if dataset == "groundwater" else 6
    for site in chosen:
        for axis in ("latitude", "longitude"):
            value = number(site[axis])
            site[axis] = None if value is None else round(value, digits)
    return sorted(chosen, key=lambda site: (str(site["region"] or ""), *(str(site[c] or "") for c in named), site["site_id"]))


def _indicators(db: sqlite3.Connection, table: str) -> list[str]:
    return [row[0] for row in db.execute(f"SELECT DISTINCT indicator FROM {table} ORDER BY 1") if row[0]]


def _indicator(db: sqlite3.Connection, dataset: str, wanted: str | None) -> set[str] | None:
    """Names on the sample sheet, and on the state and trend sheets: groundwater ammonia is only on the state sheet."""
    if not wanted:
        return None

    def exact(names: list[str]) -> set[str]:
        return {name for name in names if fold(name).replace(" ", "") == fold(wanted).replace(" ", "")}

    def part(names: list[str]) -> set[str]:
        return {name for name in names if fold(wanted) in fold(name)}

    sampled = _indicators(db, "samples")
    summaries = [name for table in ("state", "trends") if table in DATASETS[dataset]["sheets"] for name in _indicators(db, table)]
    found = exact(sampled) or part(sampled) | (exact(summaries) or part(summaries))
    if not found:
        raise WorkbookError(f"unknown indicator {wanted!r}; this file has: {', '.join(sorted({*sampled, *summaries}))}", 2)
    return found


def _trends(db: sqlite3.Connection, dataset: str, site_id: str) -> list[dict[str, Any]]:
    rows = [dict(row) for row in db.execute("SELECT * FROM trends WHERE site_id = ?", (site_id,))]
    if dataset == "air":  # one row per end year; the newest is the current trend
        newest: dict[str, dict[str, Any]] = {}
        for row in rows:
            if row["indicator"] not in newest or (whole(row["to_year"]) or 0) > (whole(newest[row["indicator"]]["to_year"]) or 0):
                newest[row["indicator"]] = row
        return [{"indicator": r["indicator"], "period_years": 10, "to_year": whole(r["to_year"]), "trend": r["trend"]} for r in newest.values()]
    return [
        {"indicator": r["indicator"], "period_years": whole(r["period_years"]), "trend": r["trend"]}
        for r in sorted(rows, key=lambda r: (r["indicator"], whole(r["period_years"]) or 0))
    ]


def _season(day: str) -> str:
    year = int(day[:4]) - (day[5:7] < "07")
    return f"{year}/{(year + 1) % 100:02d}"


def _years(in_range: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Yearly figures from one reading a day. A day LAWA lists with different readings has no single
    figure, so it is counted apart and never averaged as if it were two days."""
    years: dict[tuple[str, str], dict[str, list[dict[str, Any]]]] = {}
    for item in in_range:
        years.setdefault((item["indicator"], item["sampled"][:4]), {}).setdefault(item["sampled"], []).append(item)
    out = []
    for (indicator, year), days in sorted(years.items()):
        readings = [{s["value"]: s for s in day if s["number"] is not None} for day in days.values()]
        values = [next(iter(day.values())) for day in readings if len(day) == 1]
        peak = max(values, key=lambda s: s["number"], default={"number": None, "sampled": None})
        out.append({
            "indicator": indicator, "year": int(year), "days_measured": len(values),
            "days_without_a_figure": sum(not day for day in readings),
            "days_with_conflicting_readings": sum(len(day) > 1 for day in readings),
            "average": round(sum(s["number"] for s in values) / len(values), 1) if values else None,
            "highest_day": peak["number"], "highest_day_date": peak["sampled"], "units": "µg/m³",
        })
    return out


def _repeats(samples: list[dict[str, Any]]) -> list[str]:
    """'PM10 on 2024-05-30 (18.7 and 32.7)' for each time that has different readings of one indicator."""
    found: dict[tuple[str, str], list[str]] = {}
    for item in samples:
        values = found.setdefault((item["sampled"], item["indicator"]), [])
        if not no_figure(item) and item["value"] not in values:
            values.append(item["value"])
    return [f"{indicator} on {day.replace('T', ' at ')} ({' and '.join(values)})" for (day, indicator), values in sorted(found.items()) if len(values) > 1]


def _order_unsure(samples: list[dict[str, Any]], shown: list[dict[str, Any]]) -> list[str]:
    """Indicators with two neighbouring samples, one marked NZST and one UTC, too close to tell which came first.
    Takes every sample, because the neighbour of a shown one can be just outside the dates asked for."""
    listed = {id(item) for item in shown}
    previous: dict[str, dict[str, Any]] = {}
    unsure = set()
    for item in samples:
        before = previous.get(item["indicator"])
        if before and str(before["time_zone"])[:3] != str(item["time_zone"])[:3]:
            gap = dt.datetime.fromisoformat(before["sampled"]) - dt.datetime.fromisoformat(item["sampled"])
            if gap <= dt.timedelta(hours=13) and listed & {id(before), id(item)}:
                unsure.add(item["indicator"])
        previous[item["indicator"]] = item
    return sorted(unsure)


def _describe(db: sqlite3.Connection, dataset: str, site: dict[str, Any], rows: list[sqlite3.Row], args: Any) -> dict[str, Any]:
    samples = [sample(row, dataset) for row in rows]
    samples.sort(key=lambda s: s["sampled"], reverse=True)
    in_range = [s for s in samples if (not args.from_date or s["sampled"][:10] >= args.from_date) and (not args.to_date or s["sampled"][:10] <= args.to_date)]
    record = {key: value for key, value in site.items()}
    if "licence" in (rows[0].keys() if rows else ()):
        record["row_licences"] = sorted({str(stated(row["licence"]) or "not stated") for row in rows})
    record["samples_in_range"] = len(in_range)
    record["samples_without_a_figure"] = sum(map(no_figure, in_range))
    record["first_sample"] = in_range[-1]["sampled"] if in_range else None
    record["last_sample"] = in_range[0]["sampled"] if in_range else None
    if dataset == "lakes":
        record["first_sample_time_zone"] = in_range[-1]["time_zone"] if in_range else None
        record["last_sample_time_zone"] = in_range[0]["time_zone"] if in_range else None
        record["order_uncertain_for"] = _order_unsure(samples, in_range)
    # A site can have several results for its newest day. Give every row LAWA lists, even two that read the
    # same, so this agrees with the samples and the counts.
    latest: dict[str, list[dict[str, Any]]] = {}
    for item in in_range:
        newest = latest.setdefault(item["indicator"], [item])
        if item["sampled"][:10] == newest[0]["sampled"][:10] and item is not newest[0]:
            newest.append(item)
    record["latest"] = [item for name in sorted(latest) for item in latest[name]]
    if dataset == "air":
        record["by_year"] = _years(in_range)
        record["conflicting_readings"] = _repeats(in_range)
    if dataset == "swim-history":
        counted = [s for s in in_range if args.include_non_routine or s["sample_type"] == "Routine"]
        record["non_routine_left_out"] = len(in_range) - len(counted)
        seasons: dict[tuple[str, str], dict[str, int]] = {}
        for item in counted:
            if item["result"] not in ("green", "amber", "red"):
                raise WorkbookError(f"LAWA uses a new swimming result: {item['result']!r}", 6)
            tally = seasons.setdefault((_season(item["sampled"]), item["indicator"]), {"green": 0, "amber": 0, "red": 0})
            tally[item["result"]] += 1
        record["by_season"] = [
            {"season": season, "indicator": indicator, "tests": sum(tally.values()), **tally} for (season, indicator), tally in sorted(seasons.items())
        ]
        # The list keeps follow-up tests, each marked by sample_type: only the season counts leave them out.
        if args.result:
            in_range = [s for s in in_range if s["result"] == args.result]
            record["samples_with_that_result"] = len(in_range)
    if dataset == "lakes":
        record["state"] = [
            {"indicator": r["indicator"], "attribute": r["attribute"], "band": stated(r["band"]) or "not graded", "median": number(r["median"]), "units": r["units"], "to_year": whole(r["to_year"])}
            for r in db.execute("SELECT * FROM state WHERE site_id = ? ORDER BY indicator", (site["site_id"],))
        ]
        # The sheet repeats rows, and files some lakes under another lake's id, so match on the name too.
        scores: dict[int, float | None] = {}
        undated = []
        for r in db.execute("SELECT DISTINCT * FROM tli WHERE site_id = ?", (site["site_id"],)):
            if fold(r["lake"]) != fold(site["site"]):
                continue
            score = number(r["score"])
            score = None if score == NOT_CALCULATED else score
            year = whole(r["year"])
            if year is None:
                undated.append({"year": None, "score": score})
            elif scores.setdefault(year, score) != score:
                raise WorkbookError(f"LAWA gives two Trophic Level Index scores for {site['site']} in {r['year']}", 6)
        record["trophic_level_index"] = [{"year": year, "score": scores[year]} for year in sorted(scores)] + undated
    if dataset == "groundwater":
        record["state"] = [
            {"indicator": r["indicator"], "median": number(r["median"]), "median_text": r["median"], "units": r["units"]}
            for r in db.execute("SELECT * FROM state WHERE site_id = ? ORDER BY indicator", (site["site_id"],))
        ]
    if "trends" in DATASETS[dataset]["sheets"]:
        record["trends"] = _trends(db, dataset, site["site_id"])
    if args.samples:
        record["samples"] = in_range[: args.samples]
        record["samples_truncated"] = len(in_range) > args.samples
    return record


def answer(dataset: str, args: Any) -> dict[str, Any]:
    if not args.site and not args.region:
        raise WorkbookError("give --site NAME or --region NAME", 2)
    for name in ("from_date", "to_date"):
        value = getattr(args, name)
        if value:
            try:
                # Also accepts 20250601, so keep one spelling: dates are compared as text.
                setattr(args, name, dt.date.fromisoformat(value).isoformat())
            except ValueError:
                raise WorkbookError(f"--{name.split('_')[0]} must be a date like 2025-06-01", 2) from None
    if args.from_date and args.to_date and args.from_date > args.to_date:
        raise WorkbookError("--from must not be after --to", 2)
    if args.limit < 1 or args.samples < 0:
        raise WorkbookError("--limit must be at least 1 and --samples cannot be negative", 2)
    for again in (False, True):
        db = open_dataset(dataset, again)
        try:
            return _report(db, dataset, args)
        except sqlite3.DatabaseError as exc:  # a damaged saved copy: replace it once
            damage = exc
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            raise WorkbookError(f"LAWA's {dataset} file has a value this tool cannot read: {type(exc).__name__}: {exc}", 6) from exc
        finally:
            db.close()
    raise WorkbookError(f"the saved copy of LAWA's {dataset} file in {cache_dir()} cannot be read, even after downloading it again: {damage}", 5) from damage


def _report(db: sqlite3.Connection, dataset: str, args: Any) -> dict[str, Any]:
    about = db.execute("SELECT * FROM about").fetchone()
    newest = when(db.execute("SELECT MAX(CAST(sampled AS REAL)) FROM samples").fetchone()[0])
    indicators = _indicator(db, dataset, args.indicator)
    sampled = set(_indicators(db, "samples"))
    sites = _sites(db, dataset, args)
    warnings = [DATASETS[dataset]["note"]]
    age = (dt.date.today() - dt.date.fromisoformat(newest)).days
    warnings.append(f"LAWA updates this file about once a year. Its newest sample anywhere is {newest}, {age} days ago; check each site's own last_sample")
    if age > 730:
        warnings.append(f"STALE: no sample in this file is newer than {newest}")
    results = []
    label = ["site_id", "region", *_named(dataset)]
    for site in sites[: args.limit]:
        rows = db.execute(f"SELECT * FROM samples WHERE {' AND '.join(c + ' IS ?' for c in label)}", [site[c] for c in label]).fetchall()
        never_sampled = not rows
        rows = [row for row in rows if indicators is None or row["indicator"] in indicators]
        record = _describe(db, dataset, site, rows, args)
        if indicators:
            for part in ("state", "trends"):
                if part in record:
                    record[part] = [r for r in record[part] if any(fold(r["indicator"]).startswith(fold(name)) or fold(name).startswith(fold(r["indicator"])) for name in indicators)]
        if record["samples_without_a_figure"]:
            lost = record["samples_without_a_figure"]
            warnings.append(f"INCOMPLETE: {site['site_id']}: {lost} of {record['samples_in_range']} samples in range have no figure in LAWA's file. "
                            "They are not zero" + (", and the yearly averages and highest days leave them out" if dataset == "air" else ""))
        if site.get("also_listed_as"):
            warnings.append(f"{site['site_id']}: LAWA's file also lists this site id as {'; '.join(site['also_listed_as'])}. "
                            f"The samples here are only those filed under {_name(site)}"
                            + ("" if fold(args.site) == fold(site["site_id"]) else f"; use --site {site['site_id']} for all of them")
                            + (". The trends are for the site id as a whole" if record.get("trends") else ""))
        if record.get("order_uncertain_for"):
            warnings.append(f"ORDER UNCERTAIN: {site['site_id']}: some {', '.join(record['order_uncertain_for'])} samples a few hours apart are marked NZST and UTC, "
                            "so which came first is not certain. One may be just outside the dates asked for. They are listed by the time LAWA prints")
        repeats = record.get("conflicting_readings") or []
        if repeats:
            warnings.append(f"INCOMPLETE: {site['site_id']}: LAWA's file has different readings for the same day: {', '.join(repeats[:10])}"
                            + (f" and {len(repeats) - 10} more" if len(repeats) > 10 else "")
                            + ". The yearly averages, highest days and day counts leave those days out")
        days: dict[str, list[dict[str, Any]]] = {}
        for item in record["latest"]:
            days.setdefault(item["indicator"], []).append(item)
        several = [f"{name} on {items[0]['sampled'][:10]} ({' and '.join(s['value'] for s in items)})" for name, items in days.items() if len(items) > 1]
        if several:
            warnings.append(f"{site['site_id']}: LAWA's file has more than one result for the latest day: {', '.join(several)}. All are listed")
        absent = sorted((indicators or set()) & sampled - set(days))
        if never_sampled:
            warnings.append(f"INCOMPLETE: {site['site_id']}: LAWA's file has no samples from this site, only LAWA's own trend result. That does not mean nothing was measured there")
        elif not record["samples_in_range"]:
            warnings.append(f"{site['site_id']}: no samples match these dates and indicators")
        elif absent:
            warnings.append(f"{site['site_id']}: no samples of {', '.join(absent)} match; the samples shown are of {', '.join(sorted(days))}")
        results.append(record)
    summarised = {item["indicator"] for r in results for part in ("state", "trends") for item in r.get(part, [])}
    unsampled = sorted((summarised | (indicators or set())) - sampled)
    if unsampled:
        warnings.append(f"LAWA's file has no individual samples of {', '.join(unsampled)} under that name at any site, only its own state or trend figures")
    if (args.from_date or args.to_date) and dataset in ("air", "swim-history"):
        warnings.append(f"Counts{', averages and highest days' if dataset == 'air' else ''} for each {'year' if dataset == 'air' else 'season'} cover only the dates asked for")
    if getattr(args, "result", None):
        warnings.append("--result only chooses which tests --samples lists. The latest results and season counts cover every result")
    if (args.from_date or args.to_date) and any(r.get(part) for r in results for part in ("state", "trends", "trophic_level_index")):
        kinds = [name for part, name in (("state", "state"), ("trends", "trend"), ("trophic_level_index", "Trophic Level Index")) if any(r.get(part) for r in results)]
        warnings.append(f"The {', '.join(kinds)} figures are LAWA's own, for its own periods. They are not worked out from the dates asked for")
    if len(sites) > len(results):
        warnings.append(f"Only {len(results)} of {len(sites)} matching sites are shown; raise --limit or narrow --site")
    meta = {
        "source_url": about["url"],
        "download_page": DOWNLOAD_PAGE,
        "publisher": PUBLISHER,
        "retrieved_at": about["retrieved_at"],
        "licence": LICENCE,
        "latest_data": newest,
        "total_matches": len(sites),
        "returned": len(results),
        "truncated": len(results) < len(sites),
        "warnings": warnings,
    }
    return {"meta": meta, "results": results}


def show(dataset: str, data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"LAWA {dataset}: {meta['returned']} of {meta['total_matches']} sites")
    for r in data["results"]:
        print(f"\n{_name(r)}, {r['region']} [{r['site_id']}] " + (f"{r['first_sample']} to {r['last_sample']}" if r["samples_in_range"] else "no samples"))
        for item in r["latest"]:
            result = f" -> {item['result']}: {item['result_text']}" if item.get("result") else ""
            result += f" ({item['sample_type']} test)" if item.get("sample_type") not in (None, "Routine") else ""
            zone = f" {item['time_zone']}" if item.get("time_zone") else ""  # LAWA mixes NZST and UTC
            print(f"  {item['sampled']}{zone}  {item['indicator']}: {item['value']} {item['units'] or ''}{result}")
        for item in r.get("by_year", []):
            lost = f", {item['days_without_a_figure']} without a figure" if item["days_without_a_figure"] else ""
            lost += f", {item['days_with_conflicting_readings']} left out for conflicting readings" if item["days_with_conflicting_readings"] else ""
            if item["days_measured"]:
                print(f"  {item['year']} {item['indicator']}: average {item['average']}, highest day {item['highest_day']} on {item['highest_day_date']} ({item['days_measured']} days{lost})")
            else:
                print(f"  {item['year']} {item['indicator']}: no average{lost}")
        for item in r.get("by_season", []):
            print(f"  {item['season']} {item['indicator']}: {item['tests']} tests, {item['green']} suitable, {item['amber']} caution, {item['red']} unsuitable")
        if r.get("non_routine_left_out"):
            print(f"  {r['non_routine_left_out']} non-routine tests are not in the season counts; add --include-non-routine to count them")
        for item in r.get("state", []):
            grade = f"band {item['band'].strip()}, " if item.get("band") else ""
            median = stated(item.get("median_text")) if item["median"] is None else plain(item["median"])
            period = f", water year to June {item['to_year']}" if item.get("to_year") else ", period not given in the file"
            print(f"  state {item['indicator']}{period}: {grade}median {median or 'not stated'} {item['units'] if median and item['median'] is not None or str(median)[:1] in '<>' else ''}".rstrip())
        for item in r.get("trends", []):
            if item["trend"] != "Not assessed":
                print(f"  trend {item['indicator']}, {item['period_years'] or 'unstated number of'} years{' to ' + str(item['to_year']) if item.get('to_year') else ', end year not given' if 'to_year' in item else ''}: {item['trend']}")
        unassessed = [f"{item['indicator']} ({item['period_years'] or 'unstated number of'} years)" for item in r.get("trends", []) if item["trend"] == "Not assessed"]
        if unassessed:
            print("  trends LAWA did not assess: " + ", ".join(unassessed))
        if r.get("trophic_level_index"):
            print("  Trophic Level Index: " + ", ".join(f"{t['year'] or 'year not given'}: {'not calculated' if t['score'] is None else t['score']}" for t in r["trophic_level_index"]))
        for item in r.get("samples", []):
            result = f" {item['result']} ({item['sample_type']})" if item.get("result") else ""
            zone = f" {item['time_zone']}" if item.get("time_zone") else ""
            print(f"  sample {item['sampled']}{zone} {item['indicator']} {item['value']} {item['units'] or ''}{result}")
        if "samples" in r and not r["samples"]:
            print("  no samples to list")
        if r.get("samples_truncated"):
            print(f"  only the newest {len(r['samples'])} samples are listed; raise --samples for older ones")
    print()
    for warning in meta["warnings"]:
        print(f"! {warning}")
    print(f"Source: {meta['source_url']} (downloaded {meta['retrieved_at']})")
