#!/usr/bin/env python3
"""Find and read any series in the Stats NZ release files that carry a Series_reference column."""
from __future__ import annotations

import csv
import io
import re
import sys
import zipfile
import zlib
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from polite import FILE_TTL, Fetched, SourceError, fetch
from provenance import provenance

HOST = "www.stats.govt.nz"
CSV_PAGE = "https://www.stats.govt.nz/large-datasets/csv-files-for-download/"
LICENCE = "CC BY 4.0 (https://www.stats.govt.nz/about-us/copyright/). Attribute Stats NZ."
MAX_UNZIPPED = 2_500_000_000  # read as a stream, never held in memory
MAX_GAPS = 24
MONTHS = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]


@dataclass(frozen=True)
class Release:
    """One Stats NZ release. *title* words find its files; *prefixes* are the series ids it holds."""

    key: str
    title: tuple[str, ...]
    prefixes: tuple[str, ...]
    topics: str
    skip: tuple[str, ...] = ()
    member: str = ""  # when a zip repeats its series, read only the combined table


# In search order: when two releases share a prefix, the first is tried first.
RELEASES = [
    Release("cpi", ("consumers price index:",), ("CPIQ",), "consumer prices and inflation, quarterly", ("infoshare",)),
    Release("prices", ("selected price indexes:",), ("CPIM",), "food, rent, petrol, power, travel and other prices, monthly"),
    Release("living-costs", ("household living-costs price indexes:", "time-series"), ("HPIQ",), "living costs by household group"),
    Release("gdp", ("gross domestic product:",), ("SNEQ", "SNEA"), "GDP and economic growth", ("regional", "visualisation")),
    Release("national-accounts", ("national accounts", "income and expenditure"), ("SNEA",), "annual national accounts, industry output, capital stock"),
    Release("sector-accounts", ("national accounts (income, saving", "quarter"), ("SNEQ", "SNEA", "DDEQ"), "income, saving and net worth by sector, quarterly"),
    Release("sector-accounts-annual", ("national accounts (income, saving", "year ended"), ("SNEA",), "income, saving and net worth by sector, annual"),
    Release("regional-gdp", ("regional gross domestic product:",), ("RNAA",), "GDP by region"),
    Release("productivity", ("productivity statistics:",), ("PRDA",), "labour and multifactor productivity"),
    Release("labour", ("labour market statistics:",), ("LCIQ", "QEMQ", "HLFQ", "HLFA"),
            "wages, hourly earnings, unemployment, employment, labour cost index", member=r"lms-.*tables"),
    Release("jobs", ("employment indicators:",), ("MEIM", "MEIQ"), "filled jobs and gross earnings, monthly"),
    Release("business-employment", ("business employment data:",), ("BDCQ",), "filled jobs and earnings from business data, quarterly"),
    Release("business-financial", ("business financial data:",), ("BDCQ",), "business sales, purchases, wages and profit"),
    Release("enterprises", ("enterprise counts:",), ("BDCM",), "number of enterprises"),
    Release("business-prices", ("business price indexes:",), ("PPIQ", "CEPQ", "FPIQ", "NRGQ"), "producer, capital goods and farm expense prices"),
    Release("cards", ("electronic card transactions:",), ("ECTM", "ECTQ", "ECTA"), "card spending, retail, hospitality"),
    Release("retail", ("retail trade survey:",), ("RTTQ", "RTTA", "RTEQ"), "retail sales"),
    Release("wholesale", ("wholesale trade survey:",), ("WTSQ",), "wholesale sales"),
    Release("manufacturing", ("economic survey of manufacturing:",), ("MFGQ",), "manufacturing sales"),
    Release("balance-of-payments", ("balance of payments",), ("BOPQ", "BOPA", "IIPQ", "IIPA"), "current account, overseas debt and investment"),
    Release("trade-indexes", ("overseas trade indexes:",), ("OTPQ", "OTPA", "OTVQ", "OTVA"), "export and import prices, volumes, terms of trade"),
    Release("building-consents", ("building consents issued:",), ("BLDM", "BLDQ", "BLDA"), "homes and buildings consented"),
    Release("building-work", ("value of building work put in place:",), ("BASQ", "BASA"), "building activity"),
    Release("property-transfers", ("property transfer statistics:",), ("PTSQ", "PTSA"), "home and land transfers, buyer citizenship"),
    Release("vehicles", ("transport vehicle registrations:",), ("TPTM", "TPTQ", "TPTA"), "vehicle registrations"),
    Release("alcohol", ("alcohol available for consumption:",), ("ALCQ", "ALCA"), "alcohol available for consumption"),
    Release("council-quarterly", ("local authority statistics:",), ("LASQ", "LASA"), "council income and spending, quarterly"),
    Release("council-finance", ("local authority financial statistics:",), ("LAFA",), "finances of each council, annual"),
    Release("government-finance", ("government finance statistics",), ("GFSA",), "central, local and general government finances"),
]

MEMBER = {release.key: release.member for release in RELEASES}

STATUS_LABELS = {
    "F": "Final", "FINAL": "Final", "P": "Provisional", "PROVISIONAL": "Provisional", "R": "Revised", "REVISED": "Revised",
    "C": "Confidential", "CONFIDENTIAL": "Confidential", "S": "Suppressed", "SUPPRESSED": "Suppressed",
    "E": "Early estimate", "EXPERIMENTAL": "Experimental",
}
MAGNITUDES = {"0": "", "2": "hundreds", "3": "thousands", "4": "ten thousands", "5": "hundred thousands", "6": "millions", "9": "billions"}

COLUMN_NAMES = {
    "ref": ("series_reference", "series_ref"),
    "period": ("period", "quarter"),
    "value": ("data_value", "value", "index"),
    "status": ("status",),
    "units": ("units", "unit"),
    "magnitude": ("magnitude", "magntude"),
    "adjustment": ("seasonality",),
}
TITLE_NAMES = re.compile(r"subject|group|series_name|series_title_\d+|hlpi_name|nzhec_name|level")


def release_date(doc: dict[str, str]) -> tuple[int, int]:
    """Order files of one release by the period in their title."""
    title = doc["title"].lower()
    named = re.findall(r"\b(" + "|".join(MONTHS) + r")\s+(20\d{2})\b", title)
    if named:
        return max((int(year), MONTHS.index(month) + 1) for month, year in named)
    years = re.findall(r"\b(20\d{2})\b", title)
    return (max(map(int, years)), 0) if years else (0, 0)


def newest_files(release: Release, docs: list[dict[str, str]]) -> list[dict[str, str]]:
    found = [
        doc for doc in docs
        if doc["extension"] in {"csv", "zip"}
        and all(word in doc["title"].lower() for word in release.title)
        and not any(word in doc["title"].lower() for word in release.skip)
    ]
    newest = max(map(release_date, found), default=None)
    return [doc for doc in found if release_date(doc) == newest]


def pick_releases(text: str, docs: list[dict[str, str]]) -> list[tuple[str, list[dict[str, str]]]]:
    """Resolve --release: a key from the releases command, else words from a catalogue title."""
    want = text.strip().lower()
    for release in RELEASES:
        if release.key == want:
            return [(release.key, newest_files(release, docs))]
    words = want.split()
    found = [doc for doc in docs if words and doc["extension"] in {"csv", "zip"} and all(w in doc["title"].lower() for w in words)]
    if not found:
        raise SourceError(2, f"no release is called {text!r}; run the releases command to list them", CSV_PAGE)
    if len(found) > 6:
        raise SourceError(2, f"{text!r} matches {len(found)} files; use more words from the title", CSV_PAGE)
    return [(doc["title"], [doc]) for doc in sorted(found, key=release_date, reverse=True)]


def tables(item: Fetched, member_pattern: str = "") -> Iterator[tuple[str, list[str], Iterator[list[str]]]]:
    """Yield (file name, header, rows) for a CSV or each CSV in a zip."""
    try:
        if item.body[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(item.body)) as archive:
                members = [m for m in archive.infolist() if m.filename.lower().endswith(".csv")]
                # If the combined table is renamed, fall back to every table: slower, never wrong.
                members = [m for m in members if member_pattern and re.search(member_pattern, m.filename)] or members
                if sum(m.file_size for m in members) > MAX_UNZIPPED:
                    raise SourceError(7, "release file is larger than this skill reads", item.final_url)
                for member in members:
                    with archive.open(member) as raw:
                        # Some files carry stray Windows-1252 characters in labels.
                        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""), strict=True)
                        yield member.filename, next(reader, []), reader
        else:
            reader = csv.reader(io.StringIO(item.body.decode("utf-8-sig", "replace"), newline=""), strict=True)
            yield item.final_url.rsplit("/", 1)[-1], next(reader, []), reader
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, csv.Error) as exc:
        raise SourceError(6, f"release file could not be read: {exc}", item.final_url) from exc


def layout(header: list[str], url: str) -> tuple[dict[str, int], list[int]] | None:
    """Map columns by name. None means the table has no series ids; a half match is an error."""
    names = [re.sub(r"\s+", "_", name.strip().lower()) for name in header]
    at = {}
    for key, options in COLUMN_NAMES.items():
        at[key] = next((names.index(option) for option in options if option in names), -1)
    if at["ref"] < 0:
        return None
    lost = [key for key in ("period", "value") if at[key] < 0]
    if lost:
        raise SourceError(6, f"release file columns have changed: no {' or '.join(lost)} column in {', '.join(header[:12])}", url)
    if at["units"] < 0 and at["value"] == (names.index("index") if "index" in names else -2):
        at["units"] = -2  # the living-costs file names its value column after the unit
    return at, [i for i, name in enumerate(names) if TITLE_NAMES.fullmatch(name)]


def tidy_period(raw: str) -> str:
    text = raw.strip()
    quarter = re.fullmatch(r"(\d{4})Q([1-4])", text)
    if quarter:
        return f"{quarter.group(1)}.{int(quarter.group(2)) * 3:02d}"
    # A spreadsheet export can drop the zero from October: 2025.1 is 2025.10.
    return text + "0" if re.fullmatch(r"\d{4}\.1", text) else text


def describe(row: list[str], at: dict[str, int], titles: list[int]) -> str:
    parts: list[str] = []
    for i in titles:
        text = row[i].strip()
        if text and text.upper() not in {"NA", "N/A"} and text not in parts:
            parts.append(text)
    return " - ".join(parts)


def adjustment(title: str, stated: str = "") -> str:
    """Read the adjustment from the most specific label that names exactly one kind."""
    for label in [stated, *reversed(title.split(" - "))]:
        text = label.lower()
        kinds = []
        if re.search(r"(^|,)\s*actual\s*(,|$)|\bunadjusted\b|not seasonally adjusted", text):
            kinds.append("Not seasonally adjusted")
        if "seasonally adjusted" in text.replace("not seasonally adjusted", ""):
            kinds.append("Seasonally adjusted")
        if re.search(r"\btrend\b", text):
            kinds.append("Trend")
        if len(kinds) == 1:
            return kinds[0]
    return "Not stated in the file"


def cell(row: list[str], position: int) -> str:
    return row[position].strip() if position >= 0 else ""


def units_of(row: list[str], at: dict[str, int]) -> str:
    unit = "Index" if at["units"] == -2 else cell(row, at["units"])
    scale = MAGNITUDES.get(cell(row, at["magnitude"]))
    return f"{unit} ({scale})" if unit and scale else unit or "Not stated in the file"


def observation(row: list[str], at: dict[str, int], url: str) -> dict[str, Any]:
    raw = cell(row, at["value"]).replace(",", "")
    period = tidy_period(cell(row, at["period"]))
    if not re.fullmatch(r"\d{4}(\.\d{2})?", period):
        raise SourceError(6, f"release file has an unreadable period: {period!r}", url)
    code = cell(row, at["status"])
    value = None
    if raw and raw.upper() not in {"NA", "..", "C", "S"}:
        try:
            value = float(raw)
        except ValueError as exc:
            raise SourceError(6, f"release file has an unreadable value: {raw!r}", url) from exc
    label = STATUS_LABELS.get(code.upper(), code or "Not stated in the file")
    out: dict[str, Any] = {
        "period": period,
        "value": value,
        "status": code or None,
        "status_label": label,
        "provisional": {"Final": False, "Provisional": True}.get(label),
        "units": "Index" if at["units"] == -2 else cell(row, at["units"]) or None,
        "units_label": units_of(row, at),
    }
    magnitude = cell(row, at["magnitude"])
    if re.fullmatch(r"\d+", magnitude):
        out["magnitude"] = int(magnitude)
    return out


def month_number(period: str) -> int:
    year, _, month = period.partition(".")
    return int(year) * 12 + int(month or 12)


def usual_step(series_id: str, marks: list[int]) -> int:
    """Months between periods. Stats NZ puts the frequency in the fourth letter of the id (ECTM, CPIQ, SNCA),
    which still works when periods are missing. If the periods contradict it, use the smallest step seen."""
    steps = [b - a for a, b in zip(marks, marks[1:])]
    named = {"M": 1, "Q": 3, "A": 12}.get(series_id[3:4].upper())
    if named and all(step % named == 0 for step in steps):
        return named
    return min(steps, default=1)


def find_gaps(series_id: str, periods: list[str]) -> list[str]:
    """List periods absent between the first and last of a whole series, oldest first."""
    marks = [month_number(p) for p in periods]
    have = set(marks)
    absent = [m for m in range(marks[0], marks[-1], usual_step(series_id, marks)) if m not in have]
    return [f"{(m - 1) // 12}.{(m - 1) % 12 + 1:02d}" for m in absent]


def range_note(first: int, last: int, step: int, low: int | None, high: int | None, span: str) -> str | None:
    """Say so when the dates asked for reach past what the source has. Periods are month numbers: year * 12 + month."""
    early, late = low is not None and first - step >= low, high is not None and last + step <= high
    if not early and not late:
        return None
    where = "before and after" if early and late else "before" if early else "after"
    return f"The source has only {span}, so the part of the range {where} that is not in this answer."


def read_series(item: Fetched, wanted: str, member_pattern: str = "") -> list[dict[str, Any]]:
    """Return every distinct version of one series in a release file, oldest period first."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    usable = False
    for name, header, rows in tables(item, member_pattern):
        columns = layout(header, item.final_url)
        if columns is None:
            continue
        usable = True
        at, titles = columns
        ref = at["ref"]
        for row in rows:
            if len(row) != len(header):
                if any(c.strip() for c in row):
                    raise SourceError(6, f"release file has a broken row in {name}", item.final_url)
                continue
            if row[ref].strip().upper() != wanted:
                continue
            title = describe(row, at, titles)
            entry = found.setdefault(
                (name, title),
                {"file": name, "series_title": title, "seasonal_adjustment": adjustment(title, cell(row, at["adjustment"])), "rows": {}},
            )
            seen = observation(row, at, item.final_url)
            earlier = entry["rows"].setdefault(seen["period"], seen)
            if earlier != seen:
                raise SourceError(6, f"release file gives two values for {wanted} in {seen['period']}", item.final_url)
    if not usable:
        raise SourceError(6, "release file has no Series_reference column, so it cannot be read as series", item.final_url)
    out: list[dict[str, Any]] = []
    for entry in found.values():
        entry["observations"] = [entry["rows"][p] for p in sorted(entry["rows"], key=month_number)]
        del entry["rows"]
        # A zip can repeat one series in a detailed and a combined table.
        if not any(entry["observations"] == other["observations"] for other in out):
            out.append(entry)
    return out


def load(doc: dict[str, str]) -> Fetched:
    return fetch(doc["url"], ttl=FILE_TTL, timeout=120, allowed_hosts=frozenset({HOST}))


def releases_for(series_id: str) -> list[Release]:
    prefix = series_id.split(".", 1)[0]
    return [release for release in RELEASES if prefix in release.prefixes]


def get_series(series_id: str, docs: list[dict[str, str]], release: str | None = None) -> list[dict[str, Any]]:
    """Return the series from the first file that holds it."""
    wanted = series_id.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]+\.[A-Z0-9_]+", wanted):
        raise SourceError(2, f"series id must look like CPIQ.SE9A, got {series_id!r}", CSV_PAGE)
    if release:
        groups = pick_releases(release, docs)
    else:
        groups = [(r.key, newest_files(r, docs)) for r in releases_for(wanted)]
        if not groups:
            raise SourceError(
                2, f"no known release uses the prefix {wanted.split('.')[0]}; name one with --release, or use series-search", CSV_PAGE
            )
    read = []
    for key, files in groups:
        for doc in files:
            read.append(doc["title"])
            item = load(doc)
            source = {"dataset": doc["title"], "dataset_key": key, "url": item.final_url, "retrieved_at": item.retrieved_at}
            matches = [{**source, **entry} for entry in read_series(item, wanted, MEMBER.get(key, ""))]
            if matches:
                return matches
    if not read:
        raise SourceError(6, f"Stats NZ no longer lists a file for {', '.join(key for key, _ in groups)}; its title may have changed", CSV_PAGE)
    raise SourceError(2, f"series {wanted} is not in: {'; '.join(read)}", CSV_PAGE)


def search_series(
    words: str, docs: list[dict[str, str]], release: str | None, progress: Callable[[str], None] = lambda text: print(text, file=sys.stderr)
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, str]]]:
    """Search series ids and titles. Returns (series, files searched, files that failed)."""
    terms = words.lower().split()
    if not terms:
        raise SourceError(2, "search words cannot be empty", CSV_PAGE)
    groups = pick_releases(release, docs) if release else [(r.key, newest_files(r, docs)) for r in RELEASES]
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    searched, failed = [], []
    for key, files in groups:
        if not files:
            failed.append({"release": key, "reason": "Stats NZ no longer lists a file with this title"})
        for number, doc in enumerate(files, 1):
            if not release:
                progress(f"stats-nz: searching {doc['title']}")
            try:
                item = load(doc)
                usable = False
                for _, header, rows in tables(item, MEMBER.get(key, "")):
                    columns = layout(header, item.final_url)
                    if columns is None:
                        continue
                    usable = True
                    at, titles = columns
                    ref, when = at["ref"], at["period"]
                    known: dict[tuple[str, ...], dict[str, Any] | None] = {}
                    for row in rows:
                        if len(row) != len(header):
                            if any(c.strip() for c in row):
                                raise SourceError(6, "file has a broken row, so its series may be cut short", item.final_url)
                            continue
                        mark = (row[ref], *(row[i] for i in titles))
                        if mark in known:
                            entry = known[mark]
                        else:
                            title = describe(row, at, titles)
                            text = f"{row[ref]} {title}".lower()
                            entry = None
                            if all(term in text for term in terms):
                                entry = found.setdefault(
                                    (key, row[ref].strip(), title),
                                    {
                                        "series_id": row[ref].strip(), "series_title": title, "release": key, "dataset": doc["title"],
                                        "units": units_of(row, at), "seasonal_adjustment": adjustment(title, cell(row, at["adjustment"])),
                                        "first_period": tidy_period(row[when]), "last_period": tidy_period(row[when]), "url": item.final_url,
                                    },
                                )
                            known[mark] = entry
                        if entry is not None:
                            period = tidy_period(row[when])
                            entry["first_period"] = min(entry["first_period"], period)
                            entry["last_period"] = max(entry["last_period"], period)
                if not usable:
                    raise SourceError(6, "file has no Series_reference column", item.final_url)
                searched.append(doc["title"])
            except SourceError as exc:
                if release or exc.code == 4:
                    raise
                failed.append({"release": doc["title"], "reason": exc.message})
    if not searched:
        raise SourceError(5, "no release file could be searched: " + "; ".join(f["reason"] for f in failed[:3]), CSV_PAGE)
    return sorted(found.values(), key=lambda s: (s["release"], s["series_title"], s["series_id"])), searched, failed


def series_meta(url: str, retrieved_at: str, latest: str | None) -> dict[str, Any]:
    return provenance(url, "Stats NZ", licence=LICENCE, latest_data=latest, retrieved_at=retrieved_at)
