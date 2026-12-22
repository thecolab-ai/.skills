#!/usr/bin/env python3
"""MSD (Ministry of Social Development) benefit statistics CLI.

Read-only stdlib wrapper around MSD's public benefit statistics. No login, API
key, browser automation, cache, or data mutation.

Three sources, in this order of preference:

* the quarterly benefit fact sheet workbooks (March 2020 onwards), found from
  MSD's index page and its yearly archive pages, never from a hard-coded name;
* the monthly benefits update workbook, for figures newer than the last quarter;
* the December 2019 CSV release, kept for history from Dec_14 to Dec_19.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import math
import pathlib
import re
import sys
import urllib.parse
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, NoReturn

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import msd_workbook as mw  # noqa: E402
from result_contract import utc_now  # noqa: E402

ALLOWED_HOSTS = ("www.msd.govt.nz",)
REQUIRED_CSV_COLUMNS = frozenset({"Quarter", "Benefit_Group", "Count"})

BASE = (
    "https://www.msd.govt.nz/documents/about-msd-and-our-work/"
    "publications-resources/statistics/benefit/2019/"
)

DATASETS = {
    "national": {
        "url": BASE + "national-level-benefit-data-dec-19.csv",
        "label": "MSD national-level benefit data (Dec 2019 release)",
        "age_field": "Age_Group",
    },
    "nzs": {
        "url": BASE + "new-zealand-superannuation-and-veteran-s-pension-dec-19.csv",
        "label": "MSD NZ Superannuation and Veteran's Pension data (Dec 2019 release)",
        "age_field": "Age_group2",
    },
    "region": {
        "url": BASE + "work-and-income-region-level-benefit-data-dec-19.csv",
        "label": "MSD Work and Income region-level benefit data (Dec 2019 release)",
        "age_field": "Age_Group",
    },
}

# Last quarter in the frozen CSV release. Not the latest quarter MSD publishes.
CSV_LAST_QUARTER = "Dec_19"

PAGES = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/"
INDEX_URL = PAGES + "benefit/index.html"
MONTHLY_URL = PAGES + "monthly-reporting/"
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html)"

# Name used in MSD's workbook file names for each set of tables.
SLUGS = {
    "national": ("national-benefit",),
    "nzs": ("nzs-and-vp", "nzs-vp"),
    "sanctions": ("sanctions",),
    "wi-region": ("work-and-income-regions",),
    "regional-council": ("regional-council",),
    "ta": ("ta",),
    "auckland-board": ("auckland-boards",),
    "service-centre": ("service-centre",),
}
AREA_TYPES = {
    "ta": "district or city council area",
    "regional-council": "regional council",
    "auckland-board": "Auckland local board",
    "service-centre": "Work and Income service centre",
    "wi-region": "Work and Income region",
}

GROUPS = (
    "Jobseeker Support",
    "Sole Parent Support",
    "Supported Living Payment",
    "Youth Payment and Young Parent Payment",
    "Other Main Benefits",
)
# Output field -> heading of the matching block in MSD's workbooks.
DIMENSIONS = {
    "Gender": "gender",
    "Ethnicity": "ethnic group",
    "Age_Group": "age group",
    "Continuous_duration": "continuous duration",
}
OTHER_INCLUDES_YOUTH = (
    "In this table MSD's 'Other Main Benefits' includes Youth Payment and Young Parent Payment."
)
ROUNDING_NOTE = "MSD randomly rounds counts, so parts may not add up to the published total."
ETHNICITY_NOTE = (
    "Ethnicity is total response from December 2021: a person counts once in every group "
    "they identify with, so do not add ethnic groups together."
)


class CliExit(SystemExit):
    def __init__(self, message: str, code: int) -> None:
        super().__init__(code)
        self.message = message


def die(message: str, code: int = 1) -> NoReturn:
    print(f"msd-benefits-nz: {message}", file=sys.stderr)
    raise CliExit(message, code)


def fetch(url: str, timeout: int = 60) -> tuple[bytes, str]:
    try:
        body, _ct, final_url = nzfetch.fetch_bytes(url, timeout=timeout, allowed_hosts=ALLOWED_HOSTS)
    except nzfetch.RateLimited as e:
        die(f"network error: rate_limited calling {url}: {e}", code=4)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {e}", code=4)
    except nzfetch.FetchError as e:
        die(f"network error calling {url}: {e}", code=5)
    return body, final_url


def period_label(period: str) -> str:
    year, month = mw.period_key(period)
    return f"{dt.date(year, month, 1).strftime('%B')} {year}"


def today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


def staleness(period: str, max_months: int) -> list[str]:
    """Say so when the newest published period is older than it should be."""
    year, month = mw.period_key(period)
    now = today()
    age = (now.year - year) * 12 + now.month - month
    if age > max_months:
        return [f"Newest release found is {period_label(period)}, {age} months ago; MSD may have changed its pages."]
    return []


def meta(url: str, period: str, retrieved_at: str) -> dict[str, Any]:
    return {
        "source_url": url,
        "publisher": PUBLISHER,
        "retrieved_at": retrieved_at,
        "licence": LICENCE,
        "latest_data": period_label(period),
    }


# --------------------------------------------------------------------------- #
# Finding MSD's current workbooks
# --------------------------------------------------------------------------- #


@dataclass
class Release:
    kind: str
    period: str
    url: str
    book: mw.Workbook
    retrieved_at: str
    newest: str  # newest period MSD lists for this kind

    @property
    def label(self) -> str:
        return f"MSD benefit fact sheets, {self.kind} tables ({period_label(self.period)} release)"

    def tables(self) -> list[mw.Table]:
        """Every table whose own period matches the file name's period."""
        tables = self.book.all_tables()
        for table in tables:
            if (table.period or max(table.columns, key=mw.period_key)) != self.period:
                raise mw.WorkbookError(
                    f"{table.sheet!r} is dated {table.period or table.columns[-1]}, "
                    f"but the file name says {self.period}"
                )
        return tables


def links(page: str, stem: str) -> dict[str, str]:
    """{'Sep_26': url} for each '<stem>-<month>-<year>.xlsx' link on a page."""
    found: dict[str, str] = {}
    for href in re.findall(r'href\s*=\s*["\']([^"\']+\.xlsx)[^"\']*["\']', page, re.I):
        name = urllib.parse.unquote(html.unescape(href)).rsplit("/", 1)[-1].lower()
        match = re.fullmatch(rf"(?:\d+-)?{re.escape(stem)}-([a-z]+)-(20\d\d)\.xlsx", name)
        period = mw.parse_period(f"{match.group(1)} {match.group(2)}") if match else None
        if period:
            found.setdefault(period, urllib.parse.urljoin(INDEX_URL, html.unescape(href)))
    return found


def quarterly_links(url: str, kind: str) -> dict[str, str]:
    page = fetch(url)[0].decode("utf-8", "replace")
    found: dict[str, str] = {}
    for slug in SLUGS[kind]:
        for period, link in links(page, f"quarterly-benefit-fact-sheets-{slug}-tables").items():
            found.setdefault(period, link)
        # One 2020 file leaves "tables" out of its name.
        for period, link in links(page, f"quarterly-benefit-fact-sheets-{slug}").items():
            found.setdefault(period, link)
    return found


def open_release(kind: str, period: str, url: str, newest: str) -> Release:
    body, final_url = fetch(url)
    return Release(kind, period, final_url, mw.Workbook(body), utc_now(), newest)


def quarterly(kind: str, quarter: str | None = None) -> Release:
    """The release for a quarter, or the newest one. Raises for anything else."""
    current = quarterly_links(INDEX_URL, kind)
    if not current:
        die(f"schema error: no current {kind} workbook linked from {INDEX_URL}", code=6)
    newest = max(current, key=mw.period_key)
    wanted = quarter or newest
    if wanted in current:
        return open_release(kind, wanted, current[wanted], newest)
    first = mw.period_key(CSV_LAST_QUARTER)
    if first < mw.period_key(wanted) < mw.period_key(newest) and mw.period_key(wanted)[1] % 3 == 0:
        year = mw.period_key(wanted)[0]
        archive = PAGES + f"benefit/archive-{year}.html"
        found = quarterly_links(archive, kind)
        if wanted in found:
            return open_release(kind, wanted, found[wanted], newest)
        die(f"schema error: no {kind} workbook for {wanted} on {archive}", code=6)
    die(
        f"no rows for quarter '{wanted}'. Available quarters: every quarter from Mar_20 to {newest}"
        + (" and Dec_14 to Dec_19" if kind in {"national", "nzs", "wi-region"} else ""),
        code=2,
    )


def parse_quarter(raw: str | None) -> str | None:
    if raw is None:
        return None
    period = mw.parse_period(raw)
    if period is None or mw.period_key(period)[1] % 3:
        die(f"no rows for quarter '{raw}'. Use a quarter like Sep_26, Sep-26 or 2026-09. "
            "Available quarters: run list-quarters", code=2)
    return period


def uses_csv(quarter: str | None) -> bool:
    return quarter is not None and mw.period_key(quarter) <= mw.period_key(CSV_LAST_QUARTER)


# --------------------------------------------------------------------------- #
# December 2019 CSV release (Dec_14 to Dec_19)
# --------------------------------------------------------------------------- #


def fetch_csv_rows(
    url: str,
    keep: Callable[[dict[str, str]], bool] | None = None,
    timeout: int = 180,
    required_columns: set[str] | frozenset[str] = REQUIRED_CSV_COLUMNS,
) -> tuple[list[dict[str, str]], str]:
    try:
        body, _ct, final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.RateLimited as e:
        die(f"network error: rate_limited calling {url}: {e}", code=4)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {e}", code=4)
    except nzfetch.FetchError as e:
        die(f"network error calling {url}: {e}", code=5)
    text = body.decode("utf-8-sig", "replace")
    if text.lstrip().startswith("<"):
        die(f"schema error: expected CSV from {url}, received HTML", code=6)
    try:
        reader = csv.DictReader(io.StringIO(text))
        headers = set(reader.fieldnames or [])
        missing = sorted(set(required_columns) - headers)
        if missing:
            die(f"schema error: CSV from {url} missing required columns: {', '.join(missing)}", code=6)
        rows = []
        for row in reader:
            if "Quarter" in required_columns and row["Quarter"] is None:
                die(f"schema error: CSV from {url} is missing Quarter on line {reader.line_num}", code=6)
            if keep is not None and not keep(row):
                continue
            # A missing or unreadable count would silently reduce the total.
            if "Count" in headers and as_int(row["Count"]) is None:
                die(f"schema error: CSV from {url} has a count that is not a number: {row['Count']!r}", code=6)
            missing = sorted(column for column in required_columns if row[column] is None)
            if missing:
                die(f"schema error: CSV from {url} is missing {', '.join(missing)} on line {reader.line_num}", code=6)
            rows.append(row)
        return rows, final_url
    except csv.Error as e:
        die(f"invalid CSV from {url}: {e}", code=6)
    return [], url  # unreachable; keeps type checkers happy


def fetch_quarter_rows(
    url: str,
    quarter: str,
    *,
    required_columns: set[str] | frozenset[str] = REQUIRED_CSV_COLUMNS,
) -> tuple[list[dict[str, str]], str]:
    seen_quarters: set[str] = set()

    def keep_quarter(row: dict[str, str]) -> bool:
        q = row.get("Quarter")
        if q:
            seen_quarters.add(q)
        return q == quarter

    rows, final_url = fetch_csv_rows(url, keep_quarter, required_columns=required_columns)
    if not rows:
        quarters = sorted(seen_quarters, key=quarter_key)
        die(f"no rows for quarter '{quarter}'. Available quarters: {', '.join(quarters)}", code=2)
    return rows, final_url


QUARTER_MONTH = {"Mar": 1, "Jun": 2, "Sep": 3, "Dec": 4}


def quarter_key(raw: str) -> tuple[int, int]:
    match = re.fullmatch(r"([A-Za-z]{3})_(\d{2})", str(raw).strip())
    if not match or match.group(1).title() not in QUARTER_MONTH:
        return (0, 0)
    return (2000 + int(match.group(2)), QUARTER_MONTH[match.group(1).title()])


def as_int(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    return int(round(val))


def fmt_int(value: Any) -> str:
    number = as_int(value)
    return "n/a" if number is None else f"{number:,}"


def emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False))


def output(payload: dict[str, Any], json_flag: bool, render: Callable[[dict[str, Any]], None]) -> None:
    if json_flag:
        emit_json(payload)
    else:
        render(payload)


def ci_eq(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


def resolve_group(rows: list[dict[str, str]], wanted: str | None) -> str | None:
    """Map a user-supplied --group to an exact Benefit_Group value (case-insensitive)."""
    if not wanted:
        return None
    groups = sorted({row["Benefit_Group"] for row in rows})
    for g in groups:
        if ci_eq(g, wanted):
            return g
    # substring fallback
    matches = [g for g in groups if wanted.strip().lower() in g.lower()]
    if len(matches) == 1:
        return matches[0]
    die(
        f"unknown benefit group '{wanted}'. Available: " + ", ".join(groups)
    )
    return None


def resolve_region(rows: list[dict[str, str]], wanted: str) -> str:
    regions = sorted({row["Region"] for row in rows})
    for r in regions:
        if ci_eq(r, wanted):
            return r
    matches = [r for r in regions if wanted.strip().lower() in r.lower()]
    if len(matches) == 1:
        return matches[0]
    die(f"unknown region '{wanted}'. Available: " + ", ".join(regions))
    return ""


def aggregate(
    rows: list[dict[str, str]],
    dims: list[str],
) -> list[dict[str, Any]]:
    """Sum Count grouped by the requested dimension fields."""
    buckets: dict[tuple, int] = defaultdict(int)
    for row in rows:
        count = as_int(row.get("Count"))
        if count is None:
            continue
        key = tuple(row[dim] for dim in dims)
        buckets[key] += count
    breakdown = []
    for key, total in buckets.items():
        item = {dim: val for dim, val in zip(dims, key)}
        item["count"] = total
        breakdown.append(item)
    breakdown.sort(key=lambda x: (-x["count"], tuple(str(x.get(d, "")) for d in dims)))
    return breakdown


def csv_main_benefits(args: argparse.Namespace, quarter: str) -> None:
    ds = DATASETS["national"]
    dims: list[str] = []
    if args.gender:
        dims.append("Gender")
    if args.ethnicity:
        dims.append("Ethnicity")
    if args.age:
        dims.append("Age_Group")
    if not (args.group or dims):
        dims = ["Benefit_Group"]

    rows, final_url = fetch_quarter_rows(ds["url"], quarter, required_columns=REQUIRED_CSV_COLUMNS.union(dims))
    group = resolve_group(rows, args.group)
    if group:
        rows = [r for r in rows if r["Benefit_Group"] == group]

    total = sum(as_int(r.get("Count")) or 0 for r in rows)
    breakdown = aggregate(rows, dims) if dims else []
    payload = {
        "source": "Ministry of Social Development",
        "dataset": ds["label"],
        "url": final_url,
        "quarter": quarter,
        "period": period_label(quarter),
        "meta": meta(final_url, quarter, utc_now()),
        "benefit_group": group or "All main benefits",
        "total_recipients": total,
        "breakdown_dimensions": dims,
        "breakdown": breakdown,
        "note": "Counts include 'suppressed'/'Unspecified' categories where MSD applied confidentiality.",
    }

    def render(p: dict[str, Any]) -> None:
        print(f"MSD main benefits {p['quarter']} - {p['benefit_group']}: {fmt_int(p['total_recipients'])} recipients")
        for item in p["breakdown"]:
            label = " / ".join(str(item[d]) for d in p["breakdown_dimensions"])
            print(f"  {label}: {fmt_int(item['count'])}")
        print(f"Source: {p['dataset']}")
        print(p["url"])

    output(payload, args.json, render)


def csv_nz_super(args: argparse.Namespace, quarter: str) -> None:
    ds = DATASETS["nzs"]
    dims: list[str] = ["Benefit_Group"] if not args.group else []
    if args.age_group:
        dims.append("Age_group2")
    if args.ethnicity:
        dims.append("Ethnicity")

    rows, final_url = fetch_quarter_rows(ds["url"], quarter, required_columns=REQUIRED_CSV_COLUMNS.union(dims))
    group = resolve_group(rows, args.group)
    if group:
        rows = [r for r in rows if r["Benefit_Group"] == group]

    total = sum(as_int(r.get("Count")) or 0 for r in rows)
    breakdown = aggregate(rows, dims) if dims else []
    payload = {
        "source": "Ministry of Social Development",
        "dataset": ds["label"],
        "url": final_url,
        "quarter": quarter,
        "period": period_label(quarter),
        "meta": meta(final_url, quarter, utc_now()),
        "benefit_group": group or "NZ Superannuation and Veteran's Pension",
        "total_recipients": total,
        "breakdown_dimensions": dims,
        "breakdown": breakdown,
    }

    def render(p: dict[str, Any]) -> None:
        print(f"MSD NZ Super/Veteran's Pension {p['quarter']} - {p['benefit_group']}: {fmt_int(p['total_recipients'])} recipients")
        for item in p["breakdown"]:
            label = " / ".join(str(item[d]) for d in p["breakdown_dimensions"])
            print(f"  {label}: {fmt_int(item['count'])}")
        print(f"Source: {p['dataset']}")
        print(p["url"])

    output(payload, args.json, render)


def csv_region(args: argparse.Namespace, quarter: str) -> None:
    ds = DATASETS["region"]
    dims = ["Benefit_Group"] if not args.group else []
    if args.gender:
        dims.append("Gender")
    if args.ethnicity:
        dims.append("Ethnicity")
    if args.age:
        dims.append("Age_Group")

    rows, final_url = fetch_quarter_rows(ds["url"], quarter, required_columns=REQUIRED_CSV_COLUMNS.union(dims, {"Region"}))
    region = resolve_region(rows, args.region)
    rows = [r for r in rows if r["Region"] == region]

    group = resolve_group(rows, args.group)
    if group:
        rows = [r for r in rows if r["Benefit_Group"] == group]

    total = sum(as_int(r.get("Count")) or 0 for r in rows)
    breakdown = aggregate(rows, dims) if dims else []
    payload = {
        "source": "Ministry of Social Development",
        "dataset": ds["label"],
        "url": final_url,
        "quarter": quarter,
        "period": period_label(quarter),
        "meta": meta(final_url, quarter, utc_now()),
        "region": region,
        "benefit_group": group or "All main benefits",
        "total_recipients": total,
        "breakdown_dimensions": dims,
        "breakdown": breakdown,
        "note": "Region values are MSD Work and Income service regions, not regional councils.",
    }

    def render(p: dict[str, Any]) -> None:
        print(f"MSD region {p['region']} {p['quarter']} - {p['benefit_group']}: {fmt_int(p['total_recipients'])} recipients")
        for item in p["breakdown"]:
            label = " / ".join(str(item[d]) for d in p["breakdown_dimensions"])
            print(f"  {label}: {fmt_int(item['count'])}")
        print(f"Source: {p['dataset']}")
        print(p["url"])

    output(payload, args.json, render)


# --------------------------------------------------------------------------- #
# Quarterly workbooks (Mar_20 onwards)
# --------------------------------------------------------------------------- #


PLACE_WORDS = {"district", "city", "council", "region"}


def pick_place(options: list[str], wanted: str, what: str) -> str:
    """The place with this name, with or without "District" and the like. "Otago" is not Central Otago District."""
    key = mw.fold(wanted)
    exact = [name for name in options if mw.fold(name) == key]
    bare = [word for word in key.split() if word not in PLACE_WORDS]
    if not exact and len(bare) == len(key.split()):
        exact = [name for name in options if bare and [w for w in mw.fold(name).split() if w not in PLACE_WORDS] == bare]
    if len(exact) == 1:
        return exact[0]
    close = exact or [name for name in options if key and key in mw.fold(name)]
    if close:
        die(f"no single {what} is called '{wanted}'. Similar names: " + ", ".join(close), code=2)
    die(f"unknown {what} '{wanted}'. Available: " + ", ".join(options), code=2)
    return ""


def pick(options: list[str], wanted: str, what: str) -> str:
    """Exact match, then a unique substring. Never a guess."""
    key = mw.fold(wanted)
    exact = [name for name in options if mw.fold(name) == key]
    if len(exact) == 1:
        return exact[0]
    close = [name for name in options if key and key in mw.fold(name)]
    if len(close) == 1:
        return close[0]
    if close:
        die(f"ambiguous {what} '{wanted}'. Matches: " + ", ".join(close), code=2)
    die(f"unknown {what} '{wanted}'. Available: " + ", ".join(options), code=2)


def one_dimension(chosen: list[str]) -> str | None:
    if len(chosen) > 1:
        die(
            "MSD's workbooks from 2020 do not cross-tabulate, so ask for one breakdown at a time: "
            + ", ".join(chosen),
            code=7,
        )
    return chosen[0] if chosen else None


def requested_dimensions(args: argparse.Namespace) -> list[str]:
    flags = {
        "Gender": "gender",
        "Ethnicity": "ethnicity",
        "Age_Group": "age",
        "Continuous_duration": "duration",
        "Benefit_Subgroup": "subgroup",
    }
    return [name for name, flag in flags.items() if getattr(args, flag, False)]


def total_fields(raw: str) -> dict[str, Any]:
    item = mw.count_item(raw, "total_recipients")
    if "status" in item:
        item["total_status"] = item.pop("status")
    return item


def block(table: mw.Table, dimension: str, column: Any) -> list[dict[str, Any]]:
    """One characteristic block ('Gender', 'Age group'...) of a national table."""
    heading = DIMENSIONS[dimension]
    items = []
    for row in table.rows:
        in_block = (row.group or "").lower() == heading
        unspecified = dimension == "Ethnicity" and re.match(r"ethnicity (not |un)specified", row.label, re.I)
        if in_block or unspecified:
            items.append({dimension: row.label, **mw.count_item(row.cells[column])})
    if not items:
        die(f"MSD publishes no {dimension} breakdown in {table.sheet!r} for this quarter", code=7)
    return items


def notes_for(dimension: str | None, *extra: str) -> str:
    parts = [ROUNDING_NOTE, *extra]
    if dimension == "Ethnicity":
        parts.append(ETHNICITY_NOTE)
    return " ".join(parts)


def base_payload(release: Release) -> dict[str, Any]:
    return {
        "source": PUBLISHER,
        "dataset": release.label,
        "url": release.url,
        "quarter": release.period,
        "period": period_label(release.period),
        "newest_quarter": release.newest,
        "warnings": staleness(release.newest, 6),
        "meta": meta(release.url, release.period, release.retrieved_at),
    }


def summary_table(release: Release, column: tuple[str, str]) -> mw.Table:
    for table in release.tables():
        if table.period and column in table.columns:
            return table
    raise mw.WorkbookError(f"no {column[0]} summary table in {release.url}")


def fmt_count(item: dict[str, Any], name: str = "count") -> str:
    status = item.get("status") or item.get("total_status")
    return str(status).replace("_", " ") if item.get(name) is None else f"{item[name]:,}"


def render_breakdown(title: str) -> Callable[[dict[str, Any]], None]:
    def render(p: dict[str, Any]) -> None:
        total = fmt_count(p, "total_recipients")
        print(f"{title} - {p['benefit_group']}: {total} recipients at the end of {p['period']}")
        for item in p["breakdown"]:
            label = " / ".join(str(item[d]) for d in p["breakdown_dimensions"])
            print(f"  {label}: {fmt_count(item)}")
        for text in [*p["warnings"], p["note"]]:
            print(f"Note: {text}")
        print(f"Source: {p['dataset']}")
        print(p["url"])

    return render


def cmd_main_benefits(args: argparse.Namespace) -> None:
    quarter = parse_quarter(args.quarter)
    chosen = requested_dimensions(args)
    if quarter and uses_csv(quarter):
        if set(chosen) & {"Continuous_duration", "Benefit_Subgroup"}:
            die("--duration and --subgroup cover Mar_20 onwards", code=7)
        csv_main_benefits(args, quarter)
        return
    dimension = one_dimension(chosen)
    release = quarterly("national", quarter)
    table = summary_table(release, ("Jobseeker Support", "Number"))
    names = [column[0] for column in table.columns if column[-1] == "Number" and column[0] != "Total"]
    if set(names) != set(GROUPS):
        raise mw.WorkbookError(f"unexpected benefit groups: {', '.join(names)}")
    group = pick(names, args.group, "benefit group") if args.group else None
    column = (group or "Total", "Number")
    totals = table.total().cells

    breakdown: list[dict[str, Any]] = []
    if dimension == "Benefit_Subgroup":
        if group not in ("Jobseeker Support", "Supported Living Payment"):
            die("--subgroup needs --group 'Jobseeker Support' or --group 'Supported Living Payment'", code=2)
        for series in release.tables():
            if series.period is None and series.title.lower().startswith("characteristics") and group in series.title:
                breakdown = [
                    {dimension: row.label, **mw.count_item(row.cells[release.period])}
                    for row in series.rows if re.fullmatch(r"benefit sub ?group", row.group or "", re.I)
                ]
                break
        if not breakdown:
            raise mw.WorkbookError(f"no subgroup rows for {group}")
    elif dimension:
        breakdown = block(table, dimension, column)
    elif not group:
        dimension = "Benefit_Group"
        breakdown = [{dimension: name, **mw.count_item(totals[(name, "Number")])} for name in names]

    payload = {
        **base_payload(release),
        "benefit_group": group or "All main benefits",
        **total_fields(totals[column]),
        "breakdown_dimensions": [dimension] if dimension else [],
        "breakdown": breakdown,
        "note": notes_for(dimension, "Counts are people aged 18 to 64."),
    }
    output(payload, args.json, render_breakdown("MSD main benefits"))


def cmd_nz_super(args: argparse.Namespace) -> None:
    quarter = parse_quarter(args.quarter)
    if quarter and uses_csv(quarter):
        csv_nz_super(args, quarter)
        return
    chosen = [name for name, on in (("Age_group2", args.age_group), ("Ethnicity", args.ethnicity)) if on]
    one_dimension(chosen)
    release = quarterly("nzs", quarter)
    pensions = ["New Zealand Superannuation", "Veteran's Pension"]
    series = next(
        (t for t in release.tables() if t.period is None and all(t.find(p) for p in pensions)), None
    )
    if series is None:
        raise mw.WorkbookError("no pension totals table")
    group = pick(pensions, args.group, "benefit group") if args.group else None
    row = series.find(group) if group else series.total()
    assert row is not None
    breakdown: list[dict[str, Any]] = []
    shown = [group] if group else pensions
    if chosen:
        table = summary_table(release, (pensions[0], "Number"))
        source = "Age_Group" if chosen[0] == "Age_group2" else chosen[0]
        for pension in shown:
            for item in block(table, source, (pension, "Number")):
                item[chosen[0]] = item.pop(source)
                breakdown.append(item if group else {"Benefit_Group": pension, **item})
    elif not group:
        breakdown = [
            {"Benefit_Group": p, **mw.count_item(series.find(p).cells[release.period])}  # type: ignore[union-attr]
            for p in pensions
        ]
    payload = {
        **base_payload(release),
        "benefit_group": group or "NZ Superannuation and Veteran's Pension",
        **total_fields(row.cells[release.period]),
        "breakdown_dimensions": ([] if group else ["Benefit_Group"]) + chosen,
        "breakdown": breakdown,
        "note": notes_for(chosen[0] if chosen else None, "Counts are all ages."),
    }
    output(payload, args.json, render_breakdown("MSD NZ Super/Veteran's Pension"))


def benefit_in(table: mw.Table) -> str:
    for name in (*GROUPS, "Other Main Benefits"):
        if name.lower() in table.title.lower():
            return name
    return "Total"


def area_result(args: argparse.Namespace, kind: str, wanted: str, quarter: str | None) -> dict[str, Any]:
    dimension = one_dimension(requested_dimensions(args))
    release = quarterly(kind, quarter)
    tables = [t for t in release.tables() if t.period]
    by_benefit = [t for t in tables if ("Jobseeker Support", "Number") in t.columns and ("Total", "Number") in t.columns]
    if not by_benefit:
        raise mw.WorkbookError(f"no benefit totals by {AREA_TYPES[kind]}")
    rows: dict[str, tuple[mw.Table, mw.Row]] = {}
    for table in by_benefit:
        for row in table.rows:
            if mw.is_total(row.label):
                continue
            if row.label in rows:
                raise mw.WorkbookError(f"{row.label!r} appears twice in {release.url}")
            rows[row.label] = (table, row)
    # Names MSD uses in its other files, only when this file lacks the exact one.
    alias = {"other region": "other", "auckland city": "auckland super city"}
    if mw.fold(wanted) not in map(mw.fold, rows):
        wanted = alias.get(mw.fold(wanted), wanted)
    name = pick_place(list(rows), wanted, AREA_TYPES[kind])
    table, row = rows[name]
    names = [c[0] for c in table.columns if c[-1] == "Number" and c[0] != "Total"]
    if args.group and "youth" in args.group.lower():
        die("MSD's area tables count Youth Payment inside 'Other Main Benefits'", code=7)
    group = pick(names, args.group, "benefit group") if args.group else None

    breakdown: list[dict[str, Any]] = []
    if dimension:
        detail = next(
            (t for t in tables if t not in by_benefit and benefit_in(t) == (group or "Total") and len(t.columns) > 2),
            None,
        )
        found = detail.find(name) if detail else None
        if found is None:
            die(f"MSD does not publish {dimension} for {group or 'all main benefits'} by {AREA_TYPES[kind]}", code=7)
        for column, raw in found.cells.items():
            heading = column[0].lower()
            unspecified = dimension == "Ethnicity" and column[-1].lower() == "ethnicity not specified"
            if (len(column) > 1 and heading == DIMENSIONS.get(dimension) and "recorded" not in column[-1].lower()
                    and "not specified" not in column[-1].lower()) or unspecified:
                breakdown.append({dimension: column[-1], **mw.count_item(raw)})
        if not breakdown:
            die(f"MSD does not publish {dimension} by {AREA_TYPES[kind]} for this quarter", code=7)
    elif not group:
        dimension = "Benefit_Group"
        breakdown = [{dimension: n, **mw.count_item(row.cells[(n, "Number")])} for n in names]

    return {
        **base_payload(release),
        "area_type": kind,
        "area": name,
        "benefit_group": group or "All main benefits",
        **total_fields(row.cells[(group or "Total", "Number")]),
        "breakdown_dimensions": [dimension] if dimension else [],
        "breakdown": breakdown,
        "note": notes_for(
            dimension,
            f"'{name}' is a {AREA_TYPES[kind]}.",
            "Counts are people aged 18 to 64.",
            OTHER_INCLUDES_YOUTH,
        ),
    }


def cmd_region(args: argparse.Namespace) -> None:
    quarter = parse_quarter(args.quarter)
    if quarter and uses_csv(quarter):
        if args.duration:
            die("--duration covers Mar_20 onwards", code=7)
        csv_region(args, quarter)
        return
    payload = area_result(args, "wi-region", args.region, quarter)
    payload["region"] = payload["area"]
    output(payload, args.json, render_breakdown(f"MSD region {payload['region']}"))


def cmd_area(args: argparse.Namespace) -> None:
    quarter = parse_quarter(args.quarter)
    if quarter and uses_csv(quarter):
        die("area figures cover Mar_20 onwards. For Dec_14 to Dec_19 use `region`", code=7)
    payload = area_result(args, args.type, args.name, quarter)
    output(payload, args.json, render_breakdown(f"MSD {payload['area']} ({AREA_TYPES[args.type]})"))


SANCTION_TABLES = {
    # --by value: (words in the table title, output field, what a count is)
    "benefit": ("by benefit type", "Benefit_Group"),
    "region": ("by work and income region", "Region"),
    "children": ("by dependent children", "Dependent_children"),
    "reason": ("first reason", "First_reason"),
    "type": ("by sanction type", "Sanction_type"),
    "obligation-failures": ("obligation failures", "Measure"),
    "warrant": ("warrant to arrest", "Measure"),
    "traffic-light": ("traffic light system", "Colour"),
}


def cmd_sanctions(args: argparse.Namespace) -> None:
    quarter = parse_quarter(args.quarter)
    if quarter and uses_csv(quarter):
        die("sanctions figures cover Mar_20 onwards", code=7)
    words, name = SANCTION_TABLES[args.by]

    def find(release: Release) -> mw.Table | None:
        matches = [
            t for t in release.tables()
            if t.period is None and words in t.title.lower()
            and "enforced" not in t.title.lower()  # sanctions in force on a day, not imposed
            and not (args.by == "traffic-light" and t.title.lower() != words)
        ]
        return matches[0] if len(matches) == 1 else None

    # Each table holds five years, so the newest release answers most quarters.
    release = quarterly("sanctions")
    table = find(release)
    quarter = quarter or release.period
    if table is None or quarter not in table.columns:
        release = quarterly("sanctions", quarter)
        table = find(release)
        if table is None or quarter not in table.columns:
            die(f"no '{args.by}' sanctions table was found for {period_label(quarter)}", code=7)
    wanted = table.columns if args.trend else [quarter]
    traffic = args.by == "traffic-light"
    records = []
    for period in wanted:
        for row in table.rows:
            if row.label.lower().startswith("percentage"):
                continue
            records.append({"quarter": period, name: row.label, **mw.count_item(row.cells[period])})
    payload = {
        **base_payload(release),
        "quarter": quarter,
        "period": period_label(quarter),
        "by": args.by,
        "measure": (
            "clients by traffic light colour at the end of the quarter" if traffic
            else "obligation failures recorded during the quarter" if args.by == "obligation-failures"
            else "sanctions imposed during the quarter"
        ),
        "table_title": table.title,
        "breakdown_dimensions": [name],
        "breakdown": records,
        "note": notes_for(None, "The 'Total' row already includes the others; do not add it to them."),
    }

    def render(p: dict[str, Any]) -> None:
        print(f"MSD benefit sanctions, {p['period']} quarter - {p['measure']}")
        for item in p["breakdown"]:
            prefix = f"{item['quarter']} " if args.trend else ""
            print(f"  {prefix}{item[name]}: {fmt_count(item)}")
        for text in [*p["warnings"], p["note"]]:
            print(f"Note: {text}")
        print(p["url"])

    output(payload, args.json, render)


# --------------------------------------------------------------------------- #
# Monthly benefits update
# --------------------------------------------------------------------------- #


def monthly_release() -> Release:
    page = fetch(MONTHLY_URL)[0].decode("utf-8", "replace")
    found = links(page, "data-file-monthly-benefits-update")
    if not found:
        die(f"schema error: no monthly benefits workbook linked from {MONTHLY_URL}", code=6)
    newest = max(found, key=mw.period_key)
    return open_release("monthly", newest, found[newest], newest)


def nested(rows: list[mw.Row]) -> list[tuple[str, str | None, mw.Row]]:
    """(label, parent, row). MSD shows sub-categories only by indenting them."""
    out, parents = [], []  # type: ignore[var-annotated]
    for row in rows:
        raw = row.raw_label.replace("\xa0", " ")
        depth = len(raw) - len(raw.lstrip())
        parents = [p for p in parents if p[0] < depth]
        out.append((row.label.rstrip("*"), parents[-1][1] if parents else None, row))
        parents.append((depth, row.label.rstrip("*")))
    return out


def cmd_monthly(args: argparse.Namespace) -> None:
    release = monthly_release()
    tables = [t for t in release.tables() if t.period is None]
    if args.area:
        corners = {
            "wi-region": ("work and income region", "work and income regions"),
            "regional-council": ("regional council",),
            "ta": ("territorial authority",),
        }[args.type]
        usable = [t for t in tables if t.corner.lower() in corners]
        names = list(dict.fromkeys(r.label for t in usable for r in t.rows if not mw.is_total(r.label)))
        if not names:
            raise mw.WorkbookError(f"no monthly tables by {AREA_TYPES[args.type]}")
        alias = {"auckland super city": "auckland city"} if args.type == "ta" else {}
        area = pick_place(names, alias.get(mw.fold(args.area), args.area), AREA_TYPES[args.type])
        records = []
        for table in usable:
            row = table.find(area)
            if row is not None:
                headings = table.headings or [table.sheet]
                # The Jobseeker total sits beside rates, so its own heading is not last.
                measure = next((h for h in headings if h == "Jobseeker Support recipients"), headings[-1])
                records.append(({"measure": re.sub(r", timeseries$", "", measure)}, row, table))
    else:
        area = None
        table = next((t for t in tables if len(t.columns) >= 12 and t.find("All main benefits")), None)
        if table is None:
            raise mw.WorkbookError("no monthly main benefits table")
        records = [
            ({"Benefit": label, "parent": parent}, row, table)
            for label, parent, row in nested(table.rows)
            if not re.match(r"working-age resident population|proportion", label, re.I)
        ]
    months = max((table.columns for _, _, table in records), key=len)
    month = mw.parse_period(args.month) if args.month else release.period
    if month not in months:
        die(f"no rows for month '{args.month}'. The current file covers {months[0]} to {months[-1]}", code=2)
    ordered = sorted(months, key=mw.period_key)

    def shift(period: str, back: int) -> str:
        year, number = mw.period_key(period)
        position = year * 12 + number - 1 - back
        return mw.make_period(position % 12 + 1, position // 12)

    breakdown = []
    for item, row, table in records:
        entry = {**item, "month": month, **mw.count_item(row.cells.get(month, ""))}
        for field, back in (("previous_month", 1), ("same_month_last_year", 12)):
            period = shift(month, back)
            entry[field] = (
                {"month": period, **mw.count_item(row.cells[period])} if period in table.columns else None
            )
        if args.trend:
            entry["series"] = [{"month": p, **mw.count_item(row.cells[p])} for p in ordered if p in row.cells]
        breakdown.append(entry)
    payload = {
        **base_payload(release),
        "dataset": f"MSD monthly benefits update ({period_label(release.period)} data file)",
        "month": month,
        "period": period_label(month),
        "area": area,
        "area_type": args.type if area else None,
        "breakdown": breakdown,
        "warnings": staleness(release.newest, 3),
        "note": notes_for(
            None,
            "Main benefit counts are people aged 18 to 64 at month end; Accommodation Supplement is all ages; "
            "food grants, grants and cancels are counts during the month.",
            "Rows with a parent are part of that parent row; do not add them together.",
        ),
    }
    payload.pop("quarter")
    payload["newest_month"] = payload.pop("newest_quarter")

    def render(p: dict[str, Any]) -> None:
        print(f"MSD monthly benefits update, {p['period']}" + (f" - {p['area']}" if p["area"] else ""))
        for item in p["breakdown"]:
            parent = item.get("parent")
            label = item.get("measure") or item["Benefit"]
            if parent and parent != "All main benefits":
                label = f"  {label} [part of {parent}]"
            print(f"  {label}: {fmt_count(item)}")
            for point in item.get("series", []):
                print(f"      {point['month']}: {fmt_count(point)}")
        for text in [*p["warnings"], p["note"]]:
            print(f"Note: {text}")
        print(p["url"])

    output(payload, args.json, render)


# --------------------------------------------------------------------------- #
# Whole series
# --------------------------------------------------------------------------- #


def cmd_list_quarters(args: argparse.Namespace) -> None:
    ds = DATASETS[args.csv]
    rows, final_url = fetch_csv_rows(ds["url"])
    history = sorted({row["Quarter"] for row in rows}, key=quarter_key)
    kind = {"region": "wi-region"}.get(args.csv, args.csv)
    current = quarterly_links(INDEX_URL, kind)
    if not current:
        die(f"schema error: no current {kind} workbook linked from {INDEX_URL}", code=6)
    newest = max(current, key=mw.period_key)
    quarters = list(history)
    year, month = mw.period_key(history[-1])
    while (year, month) < mw.period_key(newest):
        year, month = (year + 1, 3) if month == 12 else (year, month + 3)
        quarters.append(mw.make_period(month, year))
    payload = {
        "source": PUBLISHER,
        "dataset": f"MSD benefit fact sheets ({args.csv})",
        "csv": args.csv,
        "url": current[newest],
        "history_url": final_url,
        "quarters": quarters,
        "latest_quarter": newest,
        "period": period_label(newest),
        "warnings": staleness(newest, 6),
        "meta": meta(INDEX_URL, newest, utc_now()),
        "note": f"{history[0]} to {history[-1]} come from the December 2019 CSV release; "
                "later quarters come from the workbook MSD published for that quarter.",
    }

    def render(p: dict[str, Any]) -> None:
        print(f"MSD {p['csv']} quarters: {', '.join(p['quarters'])}")
        print(f"Latest available quarter: {p['latest_quarter']} ({p['period']})")
        for text in [*p["warnings"], p["note"]]:
            print(f"Note: {text}")
        print(p["url"])

    output(payload, args.json, render)


GENDER_ALIASES = {
    "f": "Female", "female": "Female",
    "m": "Male", "male": "Male",
}


def workbook_series(release: Release, group: str, gender: str | None) -> dict[str, dict[str, Any]]:
    """{'Sep_26': {'count': ...}} from a national workbook's five-year tables."""
    series = [t for t in release.tables() if t.period is None]
    if gender is None:
        if group.startswith("Youth"):
            table = next((t for t in series if t.title.lower().startswith("other working-age")), None)
            row = next((r for r in table.rows if r.label.lower().startswith("youth payment/")), None) if table else None
        else:
            table = next((t for t in series if t.title.lower().startswith("summary of working-age main")), None)
            row = table.find(group) if table else None
    else:
        table = next(
            (t for t in series if t.title.lower().startswith("characteristics") and group in t.title), None
        )
        row = next(
            (r for r in table.rows if (r.group or "").lower() == "gender" and r.label == gender), None
        ) if table else None
        if table is None:
            die(f"MSD publishes no gender series for {group} after Dec_19", code=7)
    if table is None or row is None:
        raise mw.WorkbookError(f"no five-year series for {group}")
    return {period: mw.count_item(raw) for period, raw in row.cells.items()}


def cmd_trend(args: argparse.Namespace) -> None:
    group = pick(list(GROUPS), args.group, "benefit group")
    gender = None
    if args.gender:
        gender = GENDER_ALIASES.get(args.gender.strip().lower())
        if gender is None:
            die("--gender must be F/Female or M/Male", code=2)

    current = quarterly("national")
    points = {p: {**v, "source_url": current.url} for p, v in workbook_series(current, group, gender).items()}
    # The current workbook holds five years. The one published just before that
    # window holds the five years before it, which reaches back past Dec_19.
    first = min(points, key=mw.period_key)
    if mw.period_key(first) > mw.period_key("Mar_20"):
        year, month = mw.period_key(first)
        bridge = quarterly("national", mw.make_period(month - 3 or 12, year if month > 3 else year - 1))
        for period, item in workbook_series(bridge, group, gender).items():
            if mw.period_key(period) > mw.period_key(CSV_LAST_QUARTER):
                points.setdefault(period, {**item, "source_url": bridge.url})

    ds = DATASETS["national"]
    rows, csv_url = fetch_csv_rows(ds["url"])
    history: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["Benefit_Group"] == group and (gender is None or r["Gender"] == gender):
            count = as_int(r.get("Count"))
            if count is not None:
                history[r["Quarter"]] += count
    for quarter, count in history.items():
        points[quarter] = {"count": count, "source_url": csv_url}

    series = [{"quarter": q, **points[q]} for q in sorted(points, key=mw.period_key)]
    expected = (mw.period_key(series[-1]["quarter"])[0] - mw.period_key(series[0]["quarter"])[0]) * 4 + (
        mw.period_key(series[-1]["quarter"])[1] - mw.period_key(series[0]["quarter"])[1]
    ) // 3 + 1
    warnings = staleness(current.newest, 6)
    if len(series) != expected:
        warnings.append(f"PARTIAL: {expected - len(series)} quarter(s) are missing from this series.")
    notes = ["Quarters to Dec_19 are sums of MSD's December 2019 CSV rows; later quarters are MSD's published totals."]
    if group == "Other Main Benefits":
        notes.append("BREAK: to Dec_19 this excludes Youth Payment and Young Parent Payment; from Mar_20 it includes them.")
    payload = {
        "source": PUBLISHER,
        "dataset": "MSD benefit fact sheets, national series",
        "url": current.url,
        "period": f"{period_label(series[0]['quarter'])} to {period_label(series[-1]['quarter'])}",
        "benefit_group": group,
        "gender": gender or "All",
        "series": series,
        "latest": series[-1],
        "warnings": warnings,
        "note": notes_for(None, *notes),
        "meta": meta(current.url, current.period, current.retrieved_at),
    }

    def render(p: dict[str, Any]) -> None:
        print(f"MSD trend - {p['benefit_group']} (gender: {p['gender']}), {p['period']}")
        for item in p["series"]:
            print(f"  {item['quarter']}: {fmt_count(item)}")
        for text in [*p["warnings"], p["note"]]:
            print(f"Note: {text}")
        print(p["url"])

    output(payload, args.json, render)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only CLI for public MSD benefit statistics: latest quarter and month, areas, sanctions, history to 2014."
    )
    sub = parser.add_subparsers(dest="command")
    quarter_help = "Quarter like Sep_26 (default: the newest MSD has published)"

    def add(name: str, func: Callable[[argparse.Namespace], None], help_text: str) -> argparse.ArgumentParser:
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    def characteristics(command: argparse.ArgumentParser) -> None:
        command.add_argument("--quarter", help=quarter_help)
        command.add_argument("--group", help="Benefit group, e.g. 'Jobseeker Support'")
        command.add_argument("--gender", action="store_true", help="Break down by gender")
        command.add_argument("--ethnicity", action="store_true", help="Break down by ethnicity")
        command.add_argument("--age", action="store_true", help="Break down by age group")
        command.add_argument("--duration", action="store_true", help="Break down by time on benefit (Mar_20 onwards)")

    lq = add("list-quarters", cmd_list_quarters, "List the quarters available")
    lq.add_argument("--csv", choices=sorted(DATASETS), default="national", help="Which set of tables to inspect")

    mb = add("main-benefits", cmd_main_benefits, "National main-benefit recipient counts")
    characteristics(mb)
    mb.add_argument("--subgroup", action="store_true", help="Split Jobseeker Support or Supported Living Payment (e.g. Work Ready)")

    ns = add("nz-super", cmd_nz_super, "NZ Superannuation and Veteran's Pension counts")
    ns.add_argument("--quarter", help=quarter_help)
    ns.add_argument("--group", help="'New Zealand Superannuation' or \"Veteran's Pension\"")
    ns.add_argument("--age-group", action="store_true", help="Break down by age group")
    ns.add_argument("--ethnicity", action="store_true", help="Break down by ethnicity")

    rg = add("region", cmd_region, "Work and Income region main-benefit counts")
    rg.add_argument("--region", required=True, help="Work and Income region, e.g. 'Auckland Metro', 'Wellington'")
    characteristics(rg)

    ar = add("area", cmd_area, "Main-benefit counts for a council area, Auckland board or service centre")
    ar.add_argument("name", help="Area name, e.g. 'Far North District'")
    ar.add_argument("--type", choices=sorted(AREA_TYPES), default="ta", help="Kind of area (default ta: district or city council)")
    characteristics(ar)

    sa = add("sanctions", cmd_sanctions, "Benefit sanctions and the traffic light system")
    sa.add_argument("--quarter", help=quarter_help)
    sa.add_argument("--by", choices=sorted(SANCTION_TABLES), default="benefit", help="Which published table to show")
    sa.add_argument("--trend", action="store_true", help="Every quarter in the release, not just one")

    mo = add("monthly", cmd_monthly, "Monthly main-benefit figures, newer than the last quarter")
    mo.add_argument("--month", help="Month like Nov_26 (default: the newest; the file covers about 14 months)")
    mo.add_argument("--area", help="Show every monthly measure MSD publishes for one area")
    mo.add_argument("--type", choices=("ta", "regional-council", "wi-region"), default="ta", help="Kind of area for --area")
    mo.add_argument("--trend", action="store_true", help="Every month in the file, not just one")

    tr = add("trend", cmd_trend, "Quarterly series for one benefit group, December 2014 to now")
    tr.add_argument("--group", required=True, help="Benefit group, e.g. 'Sole Parent Support'")
    tr.add_argument("--gender", help="Optional gender filter: F/Female or M/Male")

    return parser


ERROR_TYPES = {
    2: "invalid_input",
    4: "blocked",
    5: "upstream_unavailable",
    6: "schema_failure",
    7: "unsupported_operation",
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    try:
        try:
            args.func(args)
        except mw.WorkbookError as exc:
            die(f"schema error: MSD's workbook layout was not recognised: {exc}", code=6)
    except CliExit as exc:
        if args.json:
            emit_json({
                "meta": {"source_url": INDEX_URL, "publisher": PUBLISHER, "retrieved_at": utc_now()},
                "results": [],
                "error": {
                    "code": exc.code,
                    "type": ERROR_TYPES.get(int(exc.code or 1), "error"),
                    "message": exc.message,
                },
            })
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
