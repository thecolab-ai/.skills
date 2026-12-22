#!/usr/bin/env python3
"""Household prices, retailer market share and retail margins for nz-electricity.

Reads Electricity Authority CSV files and MBIE's quarterly price survey workbook.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import math
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib
from typing import Any, Iterable

import nzfetch

BLOB = "https://emidatasets.blob.core.windows.net/publicdata"
MBIE_SURVEY = (
    "https://www.mbie.govt.nz/assets/Data-Files/Energy/nz-energy-quarterly-and-energy-in-nz/"
    "qsdep-report-15{month}{year}.xlsx"
)
HOSTS = ("emidatasets.blob.core.windows.net", "www.mbie.govt.nz")
EA = "Electricity Authority"
EA_LICENCE = "CC BY 4.0 (Electricity Authority website terms)"
STALE_DAYS = 200

PRICE_COLUMNS = (
    "MonthEnd",
    "NetworkReportingRegionCode",
    "NetworkReportingRegion",
    "LoadType",
    "FixedDollarPerDayInclGST",
    "VariableDollarPerkWhInclGST",
    "MonthlyNetworkMeankWh",
    "TotalMonthlyBillDollarsInclGST",
    "NetworkMonthlyChargeDollarsInclGST",
)
SHARE_COLUMNS = ("Month ended", "Region", "Participant code", "Entity name", "ICP count", "ICP share (%)")
MARGIN_FILES = {
    "by_retailer": (
        "RPCA national margin by retailer/RPCA-national-margin-by-retailer.csv",
        ("ReportingPeriodStart", "ParticipantShortName", "MarginDollarsPerMegawattHour"),
    ),
    "by_brand": (
        "RPCA national margin by brand/RPCA-national-margin-by-brand.csv",
        ("ReportingPeriodStart", "CustomerSegment", "BrandName", "ParticipantShortName", "MarginDollarsPerMegawattHour"),
    ),
    "by_region": (
        "RPCA regional margin/RPCA-regional-margin.csv",
        ("ReportingPeriodStart", "NetworkReportingRegion", "MarginDollarsPerMegawattHour"),
    ),
}
MARGIN_NOTE = (
    "Retail Price Consistency Assessment margin: the gap between a large gentailer's retail prices and its costs of "
    "supplying that retail segment, in dollars per megawatt hour. It covers Contact, Genesis, Mercury and Meridian only. "
    "It is not the 'energy margin', a profit figure or a dollar total. Regional rows name no retailer."
)
AUCKLAND_NOTE = " Greater Auckland also takes in Waitemata (Vector) and part of Counties (Counties Power)."
SURVEY_SECTIONS = {
    "Retail (c/kWh)": "retail_cents_per_kwh",
    "Lines Component (c/kWh)": "lines_cents_per_kwh",
    "Energy and Other Comp (c/kWh)*": "energy_and_other_cents_per_kwh",
}
SURVEY_NOTE = (
    "Advertised prices, not what people paid. MBIE models one household per town: about 22 kWh a day (8,000 kWh a year), "
    "low-user plan, no fixed term, prompt-payment discount taken, electric hot water on ripple control. "
    "The workbook does not say whether GST is included."
)
SPELLING = {"Blenhiem": "Blenheim"}  # the source misspells it
XL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


class RetailError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).casefold().replace("’", "'").split())


def fetch(url: str, timeout: int = 60) -> bytes:
    try:
        body, _type, _final = nzfetch.fetch_bytes(url, timeout=timeout, allowed_hosts=HOSTS, expect_json=False)
    except nzfetch.Blocked as exc:
        raise RetailError(4, f"network error: {exc}") from exc
    except nzfetch.FetchError as exc:
        # A 404 after a request to slow down must not read as "no survey for that quarter".
        raise RetailError(5, f"network error: limited, then {exc.status or 'no answer'} ({url})" if exc.limited else f"{exc} ({url})") from exc
    return body


def read_csv(url: str, columns: Iterable[str]) -> list[dict[str, str]]:
    try:
        text = fetch(url).decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text), strict=True)
        missing = [name for name in columns if name not in (reader.fieldnames or [])]
        if missing:
            raise RetailError(6, f"schema failure: {url} no longer has column(s): {', '.join(missing)}")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise RetailError(6, f"schema failure: {url} is not a readable CSV: {exc}") from exc
    if not rows:
        raise RetailError(6, f"schema failure: {url} has no rows")
    if any(None in row or None in row.values() for row in rows):
        raise RetailError(6, f"schema failure: {url} has a broken row, so part of it may be missing")
    return rows


def number(raw: str | None, what: str) -> float:
    try:
        value = float((raw or "").strip())
    except ValueError as exc:
        raise RetailError(6, f"schema failure: {what} is not a number: {raw!r}") from exc
    if not math.isfinite(value):
        raise RetailError(6, f"schema failure: {what} is not finite: {raw!r}")
    return value


def iso_date(raw: str | None, what: str) -> str:
    try:
        return dt.date.fromisoformat((raw or "").strip()).isoformat()
    except ValueError as exc:
        raise RetailError(6, f"schema failure: {what} is not a date: {raw!r}") from exc


def newest_file(folder: str, name: str) -> tuple[str, str]:
    """Return (url, yyyymmdd) of the newest <yyyymmdd>_<name> in an EMI folder."""
    found: dict[str, str] = {}
    marker = ""
    for _ in range(5):
        query = {"restype": "container", "comp": "list", "prefix": f"Datasets/Retail/{folder}/"}
        if marker:
            query["marker"] = marker
        try:
            root = ET.fromstring(fetch(f"{BLOB}?{urllib.parse.urlencode(query)}"))
        except ET.ParseError as exc:
            raise RetailError(6, f"schema failure: EMI file listing is not XML: {exc}") from exc
        for node in root.iter("Name"):
            match = re.fullmatch(rf"Datasets/Retail/{re.escape(folder)}/(\d{{8}})_{re.escape(name)}", node.text or "")
            if match:
                found[match.group(1)] = f"{BLOB}/{urllib.parse.quote(node.text or '')}"
        marker = (root.findtext("NextMarker") or "").strip()
        if not marker:
            break
    else:
        raise RetailError(6, "schema failure: EMI file listing did not finish")
    if not found:
        raise RetailError(6, f"schema failure: no {name} file in the EMI {folder} folder")
    newest = max(found)
    return found[newest], newest


def pick_names(query: str, names: Iterable[str], label: str) -> list[str]:
    """Exact name first, then the part before the bracket, then any word match."""
    names = sorted(set(names))
    wanted = fold(query)
    if not wanted:
        raise RetailError(2, f"--region must name a {label}")
    for test in (
        lambda n: fold(n) == wanted,
        lambda n: fold(n.split("(")[0]) == wanted,
        lambda n: wanted in fold(n),
    ):
        hits = [name for name in names if test(name)]
        if hits:
            return hits
    raise RetailError(2, f"no {label} matches {query!r}. Choose from: {'; '.join(names)}")


def month_floor(raw: str | None) -> str | None:
    if raw is None:
        return None
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", raw):
        raise RetailError(2, "--from must be YYYY-MM, e.g. 2025-06")
    return raw


def freshness(latest: str, today: dt.date) -> dict[str, Any]:
    age = (today - dt.date.fromisoformat(latest)).days
    note = {"latest_data": latest, "data_age_days": age}
    if age > STALE_DAYS:
        note["stale_warning"] = f"The newest figures the source has published are {age} days old."
    return note


def coverage(held: dict[str, set[str]], since: str | None, latest: str, step: int, named: bool) -> dict[str, Any]:
    """Warnings for months asked for that the source does not hold, place by place.

    held is {place: {YYYY-MM}}. A place that starts later than the file is only a gap when it was asked for by name.
    """
    count = lambda month: int(month[:4]) * 12 + int(month[5:7]) - 1  # noqa: E731
    label = lambda n: f"{n // 12}-{n % 12 + 1:02d}"  # noqa: E731
    last = count(latest)
    oldest = min(count(month) for months in held.values() for month in months)
    first = count(since) if since else last
    warnings = []
    if first < oldest and first <= oldest - step:
        warnings.append(f"INCOMPLETE: the source starts in {label(oldest)}, so the time from {since} is not in the answer.")
    for place, months in sorted(held.items()):
        begins = min(count(month) for month in months)
        due = [label(n) for n in range(last, max(first, oldest if named else begins) - 1, -step)][::-1]
        absent = [month for month in due if month not in months]
        if absent:
            warnings.append(f"INCOMPLETE: the source has no figures for {place} in {len(absent)} of the {len(due)} periods asked for, first {absent[0]}, last {absent[-1]}.")
    return {"warnings": warnings} if warnings else {}


def bills(region: str | None, load: str, since: str | None, today: dt.date) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    since = month_floor(since)
    url, _ = newest_file("RegionalPowerPrices", "AveragePowerUseAndCosts.csv")
    raw = read_csv(url, PRICE_COLUMNS)
    latest = max(iso_date(row["MonthEnd"], "MonthEnd") for row in raw)
    keep = pick_names(region, (row["NetworkReportingRegion"] for row in raw), "network region") if region else None
    kinds = {"low": "Low user", "standard": "Standard user"}
    if set(kinds.values()) - {row["LoadType"] for row in raw}:
        raise RetailError(6, "schema failure: LoadType values changed")
    rows = []
    held: dict[str, set[str]] = {}
    for row in raw:
        month = iso_date(row["MonthEnd"], "MonthEnd")
        if keep is not None and row["NetworkReportingRegion"] not in keep:
            continue
        if load != "all" and row["LoadType"] != kinds[load]:
            continue
        held.setdefault(f"{row['NetworkReportingRegion']}, {row['LoadType']}", set()).add(month[:7])
        if (month[:7] < since) if since else (month != latest):
            continue
        rows.append(
            {
                "month_end": month,
                "region": row["NetworkReportingRegion"],
                "user_type": row["LoadType"],
                "average_monthly_bill_nzd": number(row["TotalMonthlyBillDollarsInclGST"], "bill"),
                "lines_part_of_bill_nzd": number(row["NetworkMonthlyChargeDollarsInclGST"], "lines charge"),
                "daily_charge_nzd": number(row["FixedDollarPerDayInclGST"], "daily charge"),
                "unit_rate_nzd_per_kwh": number(row["VariableDollarPerkWhInclGST"], "unit rate"),
                "average_monthly_use_kwh": number(row["MonthlyNetworkMeankWh"], "use"),
            }
        )
    if not held:
        raise RetailError(2, f"the source has no {'' if load == 'all' else kinds[load].lower() + ' '}figures at all for {', '.join(sorted(keep or ['any region']))}")
    if not rows:
        raise RetailError(2, f"no figures for that choice from {since or latest[:7]}: the newest month published is {latest[:7]}")
    rows.sort(key=lambda r: (r["month_end"], r["region"], r["user_type"]))
    gaps = coverage(held, since, latest, 1, keep is not None)
    asked = [f"{place}, {kind}" for place in sorted(keep or {row["NetworkReportingRegion"] for row in raw}) for kind in (kinds.values() if load == "all" else [kinds[load]])]
    absent = [name for name in asked if name not in held]
    if absent:
        more = f" and {len(absent) - 5} more" if len(absent) > 5 else ""
        gaps["warnings"] = [*gaps.get("warnings", []), f"INCOMPLETE: the source has no figures at all for {'; '.join(absent[:5])}{more}."]
    meta = {
        **freshness(latest, today),
        **gaps,
        "publisher": EA,
        "licence": EA_LICENCE,
        "units": "New Zealand dollars including GST; kilowatt hours a month",
        "note": "Averages for a network region, not a quote. Regions are lines-company areas, so a town may sit inside a wider one."
        + (AUCKLAND_NOTE if keep and "Auckland (Vector)" in keep else ""),
    }
    return url, meta, rows


def survey_dates(today: dt.date, count: int = 5) -> list[dt.date]:
    dates = [dt.date(year, month, 15) for year in (today.year, today.year - 1, today.year - 2) for month in (11, 8, 5, 2)]
    return [day for day in dates if day <= today][:count]


def sheet_rows(body: bytes, sheet_name: str) -> list[dict[int, str]]:
    """Rows as {column index: text}. Blank cells are absent in the file, so index by cell reference."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as book:
            strings = []
            if "xl/sharedStrings.xml" in book.namelist():
                strings = ["".join(t.text or "" for t in si.iter(f"{XL}t")) for si in ET.fromstring(book.read("xl/sharedStrings.xml"))]
            targets = {r.get("Id"): r.get("Target", "") for r in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
            sheets = {s.get("name"): targets[s.get(REL_ID)] for s in ET.fromstring(book.read("xl/workbook.xml")).iter(f"{XL}sheet")}
            if sheet_name not in sheets:
                raise RetailError(6, f"schema failure: workbook has no {sheet_name!r} sheet")
            rows = []
            for row in ET.fromstring(book.read("xl/" + sheets[sheet_name].removeprefix("/xl/"))).iter(f"{XL}row"):
                cells = {}
                for cell in row.iter(f"{XL}c"):
                    value = cell.findtext(f"{XL}v")
                    if value is None:
                        value = "".join(t.text or "" for t in cell.iter(f"{XL}t"))
                    elif cell.get("t") == "s":
                        value = strings[int(value)]
                    column = 0
                    for letter in re.match(r"[A-Z]+", cell.get("r", "")).group(0):  # type: ignore[union-attr]
                        column = column * 26 + ord(letter) - 64
                    if value.strip():
                        cells[column - 1] = value.strip()
                rows.append(cells)
            return rows
    except (zipfile.BadZipFile, zlib.error, ET.ParseError, KeyError, IndexError, ValueError, AttributeError) as exc:
        raise RetailError(6, f"schema failure: unreadable price survey workbook: {exc}") from exc


def advertised(region: str | None, since: str | None, today: dt.date) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    since = month_floor(since)
    body, url, tried = b"", "", []
    for day in survey_dates(today):
        url = MBIE_SURVEY.format(month=day.strftime("%b"), year=day.year)
        try:
            body = fetch(url)
            break
        except RetailError as exc:
            if exc.code != 5 or "HTTP 404" not in str(exc):
                raise
            tried.append(day.isoformat())
    if not body:
        raise RetailError(5, f"MBIE price survey not found for the quarters dated {', '.join(tried)}; its file name may have changed")
    dates: dict[int, str] = {}
    table: dict[tuple[str, str], dict[str, float]] = {}
    section, seen = None, set()
    for cells in sheet_rows(body, "RawData"):
        label = cells.get(0, "")
        if "c/kWh" in label:
            section = SURVEY_SECTIONS.get(label)
            if section:
                seen.add(section)
                dates = {
                    i: (dt.date(1899, 12, 30) + dt.timedelta(days=int(number(v, "survey date")))).isoformat()
                    for i, v in cells.items()
                    if i
                }
            continue
        if not label or section is None or len(cells) < 2:
            continue
        for index, raw in cells.items():
            if index and index in dates:
                value = number(raw, label)
                if value:  # the source uses 0 for towns it did not yet survey
                    table.setdefault((dates[index], SPELLING.get(label, label)), {})[section] = round(value, 2)
    if seen != set(SURVEY_SECTIONS.values()):
        raise RetailError(6, "schema failure: price survey sections changed")
    latest = max(date for date, _ in table)
    keep = pick_names(region, (town for _, town in table), "surveyed town") if region else None
    rows = [
        {"date": date, "town": town, **{key: values.get(key) for key in SURVEY_SECTIONS.values()}}
        for (date, town), values in sorted(table.items())
        if ((date[:7] >= since) if since else (date == latest)) and (keep is None or town in keep)
    ]
    if not rows:
        raise RetailError(2, f"no surveys for that choice from {since or latest}: the newest is {latest}")
    held: dict[str, set[str]] = {}
    for date, town in table:
        if keep is None or town in keep:
            held.setdefault(town, set()).add(date[:7])
    meta = {
        **freshness(latest, today),
        **coverage(held, since, latest, 3, keep is not None),
        "publisher": "Ministry of Business, Innovation and Employment",
        "units": "cents per kilowatt hour, fixed charges spread over the units used",
        "note": SURVEY_NOTE,
    }
    return url, meta, rows


def retailers(region: str | None, since: str | None, today: dt.date) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    since = month_floor(since)
    url, _ = newest_file("MarketStructure", "MarketShareTrendsByNetworkReportingRegion.csv")
    raw = read_csv(url, SHARE_COLUMNS)
    latest = max(row["Month ended"] for row in raw)
    iso_date(latest, "Month ended")
    keep = set(pick_names(region, (row["Region"] for row in raw), "network region")) if region else None
    counts: dict[tuple[str, str], dict[str, int]] = {}
    held: dict[str, set[str]] = {}
    for row in raw:
        month = row["Month ended"]
        if keep is not None and row["Region"] not in keep:
            continue
        held.setdefault(row["Region"], set()).add(month[:7])
        if (month[:7] < since) if since else (month != latest):
            continue
        area = row["Region"] if keep is not None else "New Zealand"
        group = counts.setdefault((iso_date(month, "Month ended"), area), {})
        icps = number(row["ICP count"], "ICP count")
        if icps < 0 or icps != int(icps):
            raise RetailError(6, f"schema failure: ICP count is not a whole number: {row['ICP count']!r}")
        group[row["Entity name"]] = group.get(row["Entity name"], 0) + int(icps)
    if not counts:
        raise RetailError(2, f"no data for that region and period; the newest month published is {latest[:7]}")
    rows = []
    for (month, area), group in sorted(counts.items()):
        total = sum(group.values())
        for name, icps in sorted(group.items(), key=lambda item: (-item[1], item[0])):
            rows.append(
                {
                    "month_end": month,
                    "region": area,
                    "retailer": name,
                    "connections": icps,
                    "share_percent": round(100 * icps / total, 2) if total else None,
                }
            )
    meta = {
        **freshness(latest, today),
        **coverage(held, since, latest, 1, keep is not None),
        "publisher": EA,
        "licence": EA_LICENCE,
        "units": "connections (ICPs), homes and businesses together",
        "note": (
            "Share is each retailer's connections divided by all connections in that region and month. "
            "Brands under one owner are listed separately, as the source does."
            + ("" if keep is not None else " National figures add up every region in the file.")
            + (AUCKLAND_NOTE if keep and "Auckland (Vector)" in keep else "")
        ),
    }
    return url, meta, rows


def margins(company: str | None) -> dict[str, Any]:
    """RPCA margins, or an explicit unavailable state. Never raises."""
    result: dict[str, Any] = {
        "measure": "Retail Price Consistency Assessment margin",
        "units": "NZD per megawatt hour",
        "note": MARGIN_NOTE,
        "publisher": EA,
        "licence": EA_LICENCE,
        "status": "ok",
        "source_urls": {},
        "by_retailer": [],
        "by_brand": [],
        "by_region": [],
        "errors": [],
    }
    for key, (path, columns) in MARGIN_FILES.items():
        url = f"{BLOB}/Datasets/Retail/{urllib.parse.quote(path)}"
        result["source_urls"][key] = url
        try:
            for row in read_csv(url, columns):
                item: dict[str, Any] = {
                    "period_start": iso_date(row["ReportingPeriodStart"], "ReportingPeriodStart"),
                    "margin_nzd_per_mwh": number(row["MarginDollarsPerMegawattHour"], "margin"),
                }
                for source, name in (
                    ("ParticipantShortName", "retailer"),
                    ("BrandName", "brand"),
                    ("CustomerSegment", "customer_segment"),
                    ("NetworkReportingRegion", "region"),
                ):
                    if source in columns:
                        item[name] = row[source]
                if company and "retailer" in item and fold(company) not in fold(item["retailer"]):
                    continue
                result[key].append(item)
        except RetailError as exc:
            result["errors"].append(f"{key}: {exc}")
    if len(result["errors"]) == len(MARGIN_FILES):
        result["status"] = "unavailable"
    elif result["errors"]:
        result["status"] = "partial"
    elif company and not result["by_retailer"]:
        result["status"] = "company_not_covered"
    periods = [row["period_start"] for key in MARGIN_FILES for row in result[key]]
    result["latest_period_start"] = max(periods) if periods else None
    return result
