"""Housing register and emergency housing figures from MSD's workbooks.

MSD publishes two totals with similar names. They are never mixed here:

* Housing Register - eligible applicants who are not already in social housing;
* Social Housing Register - the Housing Register plus the Transfer Register
  (people already in social housing who are eligible to move).
"""
from __future__ import annotations

import datetime as dt
import html
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import msd_workbook as mw  # noqa: E402
import nzfetch  # noqa: E402
from result_contract import utc_now  # noqa: E402

HOSTS = frozenset({"www.msd.govt.nz"})
PAGES = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/housing/"
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html)"

# What is wanted -> (page that links it, start of the file name, months before it looks stale)
FILES = {
    "register-quarterly": ("housing-register.html", "housing-register", 6),
    "register-monthly": ("monthly-housing-reporting.html", "sh-national-monthly", 3),
    "emergency-monthly": ("monthly-housing-reporting.html", "eh-national-monthly", 3),
    "emergency-areas": ("emergency-housing.html", "emergency-housing-grants-tla", 6),
}

HOUSING_REGISTER = "Housing Register"
DEFINITIONS = {
    "Housing Register": (
        "Applicants assessed as eligible for social housing and ready to be matched. "
        "Excludes people already in social housing."
    ),
    "Transfer Register": "People already living in social housing who are eligible to move to another property.",
    "Social Housing Register": "The Housing Register and the Transfer Register together.",
}
PRIORITIES = {
    "A": "Priority A: at risk, a severe and persistent housing need that must be addressed immediately",
    "B": "Priority B: a serious housing need, significant and persistent",
}
ROUNDING = (
    "MSD randomly rounds counts to base 3, so parts may not add up to the published total. "
    "Suppressed values are hidden by MSD and are not worked out from totals."
)
AREA_SHEETS = {
    "ta": ("TA", "TA summary", "district or city council area"),
    "auckland-board": ("Auckland City Board", "Akl Bd - summary", "Auckland local board"),
}


class HousingError(Exception):
    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def fetch(url: str) -> tuple[bytes, str]:
    try:
        body, _type, final_url = nzfetch.fetch_bytes(url, timeout=60, allowed_hosts=HOSTS)
    except nzfetch.RateLimited as exc:
        raise HousingError(f"network error: rate_limited: retry_after={exc.retry_after}: {exc}", 4) from exc
    except nzfetch.Blocked as exc:
        raise HousingError(f"network error: {exc}", 4) from exc
    except nzfetch.FetchError as exc:
        raise HousingError(f"upstream unavailable: {exc}", 5) from exc
    return body, final_url


def label(period: str) -> str:
    year, month = mw.period_key(period)
    return f"{dt.date(year, month, 1).strftime('%B')} {year}"


def today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


class Release:
    """The newest workbook of one kind, found from the page that links it."""

    def __init__(self, kind: str) -> None:
        page_name, stem, max_age = FILES[kind]
        page_url = PAGES + page_name
        page = fetch(page_url)[0].decode("utf-8", "replace")
        found: dict[str, str] = {}
        for href in re.findall(r'href\s*=\s*["\']([^"\']+\.xlsx)[^"\']*["\']', page, re.I):
            url = urllib.parse.urljoin(page_url, html.unescape(href))
            name = urllib.parse.unquote(url).rsplit("/", 1)[-1].lower()
            match = re.fullmatch(rf"{re.escape(stem)}-([a-z]+)-(20\d\d)\.xlsx", name)
            period = mw.parse_period(f"{match.group(1)} {match.group(2)}") if match else None
            if period:
                found[period] = url
        if not found:
            raise HousingError(f"schema error: no {stem} workbook linked from {page_url}", 6)
        self.period = max(found, key=mw.period_key)
        body, self.url = fetch(found[self.period])
        self.book = mw.Workbook(body)
        self.retrieved_at = utc_now()
        year, month = mw.period_key(self.period)
        age = (today().year - year) * 12 + today().month - month
        self.warnings = (
            [f"Newest release found is {label(self.period)}, {age} months ago; MSD may have changed its pages."]
            if age > max_age else []
        )

    def series(self, sheet: str) -> list[mw.Table]:
        """Time series on a sheet, checked against the file name's period."""
        if sheet not in self.book.paths:
            raise mw.WorkbookError(f"sheet {sheet!r} is missing")
        tables = [t for t in self.book.tables(sheet) if t.period is None]
        if not tables:
            raise mw.WorkbookError(f"no tables on {sheet!r}")
        for table in tables:
            if max(table.columns, key=mw.period_key) != self.period:
                raise mw.WorkbookError(f"{sheet!r} ends at {table.columns[-1]}, but the file name says {self.period}")
        return tables

    def payload(self, dataset: str) -> dict[str, Any]:
        return {
            "source": PUBLISHER,
            "dataset": dataset,
            "url": self.url,
            "as_at": label(self.period),
            "warnings": list(self.warnings),
            "meta": {
                "source_url": self.url,
                "publisher": PUBLISHER,
                "retrieved_at": self.retrieved_at,
                "licence": LICENCE,
                "latest_data": label(self.period),
            },
        }


PLACE_WORDS = {"district", "city", "council", "local", "board"}


def pick(options: list[str], wanted: str, what: str) -> str:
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
        raise HousingError(f"no single {what} is called '{wanted}'. Similar names: " + ", ".join(close), 2)
    raise HousingError(f"unknown {what} '{wanted}'. Available: " + ", ".join(options), 2)


def history(row: mw.Row) -> list[dict[str, Any]]:
    return [
        {"as_at": label(p), **mw.count_item(row.cells[p])} for p in sorted(row.cells, key=mw.period_key)
    ]


def grid(book: mw.Workbook, sheet: str, corner: str) -> dict[str, dict[str, str]]:
    """{'Far North District': {'A': '360', ..., 'Total': '372'}} from a two-row header."""
    if sheet not in book.paths:
        raise mw.WorkbookError(f"sheet {sheet!r} is missing")
    rows = book.rows(sheet)
    for index, cells in enumerate(rows[:-1]):
        if len(cells) > 1 and mw.text(cells[1]) == corner:
            break
    else:
        raise mw.WorkbookError(f"no {corner!r} heading on {sheet!r}")
    heads = {i: mw.text(c) for i, c in enumerate(rows[index + 1]) if i > 1 and mw.text(c)}
    if "Total" not in heads.values():
        raise mw.WorkbookError(f"no Total column on {sheet!r}")
    out: dict[str, dict[str, str]] = {}
    for cells in rows[index + 2:]:
        name = mw.text(cells[1]) if len(cells) > 1 else ""
        if not name:
            break
        out[name] = {head: (cells[i] if i < len(cells) else "") for i, head in heads.items()}
    return out


def register(area: str | None, area_type: str | None, by: str | None, trend: bool) -> dict[str, Any]:
    if by == "area" and area:
        raise HousingError("use --area or --by area, not both", 2)
    if area_type and not area and by != "area":
        raise HousingError("--type needs --area NAME or --by area; without one the figures are national", 2)
    area_type = area_type or "ta"
    if area is None and by is None:
        release = Release("register-monthly")
        table = next((t for t in release.series("Social Housing") if t.corner == "Register population"), None)
        rows = {name: table.find(name) for name in DEFINITIONS} if table else {}
        if not rows or not all(rows.values()):
            raise mw.WorkbookError("the three register totals were not found")
        records = []
        for name, definition in DEFINITIONS.items():
            row = rows[name]
            item = {"population": name, **mw.count_item(row.cells[release.period]), "definition": definition}
            if trend:
                item["series"] = history(row)
            records.append(item)
        return {
            **release.payload("MSD monthly housing reporting: Social Housing Register"),
            "population": "all three registers, listed separately",
            "breakdown": "register",
            "records": records,
            "note": "Two totals have similar names. 'Housing Register' leaves out transfers; "
                    f"'Social Housing Register' includes them. Do not add these rows together. {ROUNDING}",
        }

    release = Release("register-quarterly")
    corner, summary_sheet, what = AREA_SHEETS[area_type]
    base = {
        **release.payload("MSD Housing Register workbook"),
        "population": HOUSING_REGISTER,
        "definition": DEFINITIONS[HOUSING_REGISTER],
        "breakdown": by or "area total",
        "area": None,
        "area_type": area_type if area or by == "area" else None,
        "note": f"Housing Register only: people already in social housing (transfers) are not counted. {ROUNDING}",
    }
    if area is None and by != "area":
        sheet, wanted = {"priority": ("Priority", "Priority"), "bedrooms": (
            "Demographics", "Assessed number of bedrooms required")}[by or ""]
        table = next((t for t in release.series(sheet) if t.corner == wanted), None)
        if table is None:
            raise mw.WorkbookError(f"no national table by {by}")
        records = []
        for row in (r for r in table.rows if not mw.is_total(r.label)):
            name = PRIORITIES.get(row.label.removeprefix("Priority "), row.label) if by == "priority" else row.label
            item = {by: name, **mw.count_item(row.cells[release.period])}
            if trend:
                item["series"] = history(row)
            records.append(item)
        return {**base, "total": mw.count_item(table.total().cells[release.period]), "records": records}

    summary = release.series(summary_sheet)[0]
    if by == "area":
        records = [
            {"area": row.label, **mw.count_item(row.cells[release.period]), **({"series": history(row)} if trend else {})}
            for row in summary.rows if not mw.is_total(row.label)
        ]
        return {**base, "total": mw.count_item(summary.total().cells[release.period]), "records": records}

    # MSD calls the same council "Auckland City" here and "Auckland Super City" elsewhere.
    wanted = "Auckland City" if area_type == "ta" and mw.fold(area) == "auckland super city" else area
    assert wanted is not None
    name = pick([r.label for r in summary.rows if not mw.is_total(r.label)], wanted, what)
    row = summary.find(name)
    assert row is not None
    total = mw.count_item(row.cells[release.period])
    result = {**base, "area": name, "total": total}
    if trend or by is None:
        result["series"] = history(row)
    if by is None:
        return {**result, "records": [{"area": name, **total}]}
    if trend:
        raise HousingError(f"MSD publishes {by} by area for the newest quarter only; drop --trend or --by", 7)
    prefix = "TA" if area_type == "ta" else "Akl Bd"
    sheet = f"{prefix} - {'priority' if by == 'priority' else 'bedrooms required'}"
    found = {mw.fold(k): v for k, v in grid(release.book, sheet, corner).items()}.get(mw.fold(name))
    if found is None:
        raise mw.WorkbookError(f"{name!r} is missing from {sheet!r}")
    if mw.count_item(found["Total"]) != total:
        raise mw.WorkbookError(f"{sheet!r} and {summary_sheet!r} disagree on the total for {name!r}")
    bedrooms = {"1": "1 bedroom", "5+": "5 or more bedrooms", **{n: f"{n} bedrooms" for n in "234"}}
    names = PRIORITIES if by == "priority" else bedrooms
    result["records"] = [
        {by: names.get(head, head), **mw.count_item(raw)}
        for head, raw in found.items() if head != "Total"
    ]
    return result


EMERGENCY_AREA_COLUMNS = (
    # Small-area ethnicity, age and duration columns exist but are mostly
    # suppressed, so only the headline columns are returned.
    ("Number of Grants", "grants in the quarter", "count"),
    ("Number of Primary Applicants", "primary applicants in the quarter", "count"),
    ("Total Amount Granted", "total amount granted in the quarter", "NZD"),
    ("Average Amount Granted", "average amount granted", "NZD"),
    ("Number of Households", "households in emergency housing at the end of the quarter", "count"),
    ("Number of Adults", "adults in emergency housing at the end of the quarter", "count"),
    ("Number of Children", "children in emergency housing at the end of the quarter", "count"),
)


def emergency(area: str | None, trend: bool) -> dict[str, Any]:
    if area is None:
        release = Release("emergency-monthly")
        records = []
        for table in release.series("Emergency Housing"):
            for row in table.rows:
                money = "amount" in row.label.lower()
                item = {
                    "section": table.corner,
                    "measure": row.label,
                    "unit": "NZD" if money else "weeks" if "average consecutive weeks" in row.label.lower() else "count",
                    **mw.count_item(row.cells[release.period], "value"),
                }
                if trend:
                    item["series"] = [
                        {"as_at": label(p), **mw.count_item(row.cells[p], "value")}
                        for p in sorted(row.cells, key=mw.period_key)
                    ]
                records.append(item)
        return {
            **release.payload("MSD monthly housing reporting: Emergency Housing Grants"),
            "area": None,
            "records": records,
            "note": "'High level statistics' cover grants made during the month; the other sections count "
                    f"people or households on the last day of the month. A household can get several grants. {ROUNDING}",
        }

    if trend:
        raise HousingError("MSD's emergency housing area file covers one quarter; drop --trend", 7)
    release = Release("emergency-areas")
    sheet = next(iter(release.book.paths))
    rows = release.book.rows(sheet)
    stated = " ".join(mw.text(c) for cells in rows[:8] for c in cells if mw.text(c))
    dates = [p for p in (mw.parse_period(" ".join(m)) for m in re.findall(r"([A-Z][a-z]{2,8}) (20\d\d)", stated)) if p]
    if release.period not in dates:
        raise mw.WorkbookError(f"the emergency housing area file does not say it covers {label(release.period)}")
    start = next((i for i, c in enumerate(rows) if c and mw.text(c[0]) == "Territorial Local Authority"), None)
    if start is None:
        raise mw.WorkbookError("no 'Territorial Local Authority' heading")
    heads = {mw.text(c): i for i, c in reversed(list(enumerate(rows[start])))}
    missing = [column for column, _, _ in EMERGENCY_AREA_COLUMNS if column not in heads]
    if missing:
        raise mw.WorkbookError(f"missing columns: {', '.join(missing)}")
    places: dict[str, list[str]] = {}
    for cells in rows[start + 1:]:
        if not cells or not mw.text(cells[0]) or len([c for c in cells if mw.text(c)]) < 5:
            break
        places[mw.text(cells[0])] = cells
    wanted = "Auckland Super City" if mw.fold(area) == "auckland city" else area
    name = pick([p for p in places if not mw.is_total(p)], wanted, "district or city council area")
    return {
        **release.payload("MSD Emergency Housing Special Needs Grants by territorial authority"),
        "area": name,
        "area_type": "ta",
        "records": [
            {"measure": measure, "unit": unit, **mw.count_item(places[name][heads[column]], "value")}
            for column, measure, unit in EMERGENCY_AREA_COLUMNS
        ],
        "note": f"Areas MSD does not list had no figures published this quarter. {ROUNDING}",
    }
