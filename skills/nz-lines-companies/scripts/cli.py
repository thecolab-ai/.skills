#!/usr/bin/env python3
"""NZ electricity lines companies: reliability, past interruptions, worst feeders and finances."""
from __future__ import annotations

import csv
import gzip
import html
import io
import re
import urllib.parse
import zlib
from datetime import date, datetime, timedelta
from typing import Any, Iterator

from support import ArgumentParser, SkillError, day, decode, fetch, fold, number, one_of, page, positive, run

PAGE = ("https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/"
        "information-disclosed-by-electricity-distributors/")
HOSTS = ("www.comcom.govt.nz",)
PUBLISHER = "Commerce Commission"
LICENCE = "CC BY 4.0 (https://www.comcom.govt.nz/using-our-website/copyright/)"
FILES = {
    "performance": r"EDB_PAT_[^\"]*csv\.gz",
    "interruptions": r"EDB_ID_10a_interruptions_[^\"]*csv\.gz",
    "feeders": r"EDB_ID_10vi_worst_feeders_[^\"]*csv\.gz",
}
MAX_ROWS = 2_000_000
YEAR_NOTE = "Years end on 31 March: 2026 is April 2025 to March 2026."
CHANGES = {
    "Nelson Electricity": "Network Tasman acquired Nelson Electricity from 31 March 2026.",
    "Firstlight Network": "Powerco acquired Firstlight Network on 31 July 2026.",
}
STORM_NOTE = "One big storm can dominate a year, so look at several years before comparing companies."


def download(kind: str) -> tuple[str, dict[str, Any], bytes]:
    """Find the current file on the Commission's page; names change with each release."""
    text = decode_page(fetch(PAGE, HOSTS))
    links = sorted({html.unescape(link) for link in re.findall(rf'href="([^"]*/{FILES[kind]})"', text)})
    if len(links) != 1:
        raise SkillError(6, f"schema failure: expected one {kind} file on the Commerce Commission page, found {len(links)}")
    url = urllib.parse.urljoin(PAGE, links[0])
    release = re.search(r"(20\d{2})[.-](\d{1,2})", links[0])
    extra = {"source_url": url, "source_page": PAGE, "file_release": f"{release.group(1)}-{int(release.group(2)):02d}" if release else None}
    return url, extra, fetch(url, HOSTS)


def decode_page(body: bytes) -> str:
    text = body.decode("utf-8", "replace")
    if "EDB" not in text:
        raise SkillError(6, "schema failure: the Commerce Commission page no longer lists the disclosure files")
    return text


def stream(body: bytes, name: str, columns: tuple[str, ...]) -> Iterator[dict[str, str]]:
    """Rows of a gzipped CSV, read as a stream because the file is large once unpacked."""
    try:
        with gzip.open(io.BytesIO(body), "rt", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, [])
            missing = [column for column in columns if column not in header]
            if missing:
                raise SkillError(6, f"schema failure: {name} no longer has column(s): {', '.join(missing)}")
            index = [header.index(column) for column in columns]
            seen = 0
            for seen, row in enumerate(reader, 1):
                if seen > MAX_ROWS:
                    raise SkillError(6, f"schema failure: {name} has more than {MAX_ROWS} rows")
                if len(row) != len(header):
                    raise SkillError(6, f"schema failure: {name} row {seen} has {len(row)} columns, expected {len(header)}")
                yield {column: row[i] for column, i in zip(columns, index)}
            if not seen:
                raise SkillError(6, f"schema failure: {name} has no rows")
    except (OSError, EOFError, zlib.error, UnicodeDecodeError, csv.Error) as exc:
        raise SkillError(6, f"schema failure: {name} is not a complete gzipped CSV: {exc}") from exc


def value(raw: str, what: str) -> float | None:
    return None if raw in ("", "NA") else number(raw, what)


SUMMARY = {
    "SAIDI": "minutes_without_power",
    "SAIFI": "power_cuts_per_customer",
    "Customer numbers": "customers",
    "Line charge revenue": "line_charge_revenue_nzd",
    "Regulatory profit": "regulatory_profit_nzd",
    "Return on investment": "return_on_investment",
    "Regulatory asset base": "asset_base_nzd",
    "Capital expenditure": "capital_spending_nzd",
    "Operating expenditure": "operating_spending_nzd",
    "Total line length": "line_length_km",
}


def performance() -> tuple[dict[tuple[str, int], dict[str, Any]], dict[str, Any]]:
    """{(company, year): summary figures plus minutes by cause}"""
    _url, extra, body = download("performance")
    table: dict[tuple[str, int], dict[str, Any]] = {}
    columns = ("tab", "section", "edb", "year", "source", "category", "selection", "value")
    for row in stream(body, "performance file", columns):
        if row["source"] != "ID":
            continue  # Everything else is a forecast.
        cause_row = row["section"] == "Reliability by cause" and row["category"] in ("SAIDI", "SAIFI")
        if not (cause_row or (row["tab"] == "Summary data" and row["selection"] in SUMMARY)):
            continue
        entry = table.setdefault((row["edb"], int(number(row["year"], "year"))), {"SAIDI": {}, "SAIFI": {}})
        amount = value(row["value"], row["selection"])
        if cause_row:
            entry[row["category"]][row["selection"]] = amount
        else:
            entry[SUMMARY[row["selection"]]] = amount
    if not table:
        raise SkillError(6, "schema failure: no disclosed results in the performance file")
    newest = max(year for _, year in table)
    for (company, year), entry in table.items():
        absent = [name for name in SUMMARY.values() if name not in entry]
        if absent or not entry["SAIDI"]:
            raise SkillError(6, f"schema failure: {company} {year} is missing {', '.join(absent) or 'causes'}")
    extra["latest_data"] = f"{newest}-03-31"
    age = date.today().year - newest
    if age > 1:
        extra["stale_warning"] = f"The newest disclosure year is {newest}."
    return table, extra


PLANNED = "Planned interruption"
HEADLINES = {"SAIDI": "minutes_without_power", "SAIFI": "power_cuts_per_customer"}
# Causes agree with the total when the gap is no more than rounding: half a hundredth of a minute, half a thousandth of a cut.
SAME = {"SAIDI": 0.005000001, "SAIFI": 0.000500001}
SPLIT_NOTE = "INCOMPLETE: unplanned figures are left out for {}: the published causes do not add up to the published total."


def split(entry: dict[str, Any], measure: str, planned: bool) -> float | None:
    """Planned is one published figure. Unplanned is a sum, so it is given only if the causes come within 1% of the published total.

    A blank cause can mean none or not disclosed. Agreement with the total tells them apart. mismatch() says how far apart they are.
    """
    causes, places = entry[measure], 1 if measure == "SAIDI" else 2
    if planned:
        return tidy(causes.get(PLANNED), places)
    known = {cause: amount for cause, amount in causes.items() if amount is not None}
    headline = entry[HEADLINES[measure]]
    if headline is None or not known or abs(sum(known.values()) - headline) > 0.01 * headline + 1e-9:
        return None
    return tidy(sum(amount for cause, amount in known.items() if cause != PLANNED), places)


def blank_warning(rows: list[dict[str, Any]], names: tuple[str, ...]) -> list[str]:
    """Figures the source leaves blank or marks NA."""
    gaps = [f"{name} for {', '.join(empty)}" for name in names if (empty := [f"{row['company']} {row['year']}" for row in rows if row[name] is None])]
    return [f"INCOMPLETE: the source has no {'; no '.join(gaps)}."] if gaps else []


def mismatch(entry: dict[str, Any], measure: str) -> str:
    """How the causes differ from the published total, or "" where they agree. For a tiny total, 1% is less than rounding."""
    known, headline = [amount for amount in entry[measure].values() if amount is not None], entry[HEADLINES[measure]]
    unit, places = ("minutes", 3) if measure == "SAIDI" else ("power cuts", 4)
    if headline is None or not known:
        return f"there are no published {unit} to compare"
    total = sum(known)
    return "" if abs(total - headline) <= min(SAME[measure], 0.01 * headline + 1e-9) else f"{total:.{places}f} {unit} by cause, {headline:.{places}f} published"


def split_warning(rows: list[dict[str, Any]], table: dict[tuple[str, int], dict[str, Any]]) -> list[str]:
    short, near = [], []
    for row in rows:
        name, entry = f"{row['company']} {row['year']}", table[row["company"], row["year"]]
        for measure, field in (("SAIDI", "unplanned_minutes"), ("SAIFI", "unplanned_cuts_per_customer")):
            if said := mismatch(entry, measure):
                (short if row[field] is None else near).append(f"{name} ({said})")
    return ([SPLIT_NOTE.format(", ".join(short))] if short else []) + (
        [f"INCOMPLETE: unplanned figures can be slightly out for {', '.join(near)}: the published causes do not quite add up to the published total."] if near else [])


def cause_rows(company: str, year: int, entry: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """One row for each cause named under either measure, and what to say about figures that are blank or do not add up."""
    minutes, cuts, warnings = entry["SAIDI"], entry["SAIFI"], []
    rows = [{"company": company, "year": year, "cause": cause, "minutes": tidy(minutes.get(cause), 1), "power_cuts": tidy(cuts.get(cause), 3)}
            for cause in sorted(minutes.keys() | cuts.keys(), key=lambda cause: (-(minutes.get(cause) or 0), -(cuts.get(cause) or 0), cause))]
    for measure, field in (("SAIDI", "minutes"), ("SAIFI", "power_cuts")):
        empty = [row["cause"] for row in rows if row[field] is None]
        gap = f"{company} {year}: the source has no {field} for {', '.join(empty)}" if empty else ""
        if said := mismatch(entry, measure):
            warnings.append(f"INCOMPLETE: {gap or f'{company} {year}'}{';' if gap else ':'} the {field.replace('_', ' ')} by cause do not add up to the published total ({said}).")
        elif empty:
            warnings.append(f"{gap}. The other causes add up to the published total, so it is none or close to it.")
    return rows, warnings


def year_gaps(table: dict[tuple[str, int], Any], companies: list[str], years: list[int], start: int | None) -> list[str]:
    """Disclosure years asked for that the file does not hold."""
    known = sorted({year for _, year in table})
    gaps = [f"INCOMPLETE: disclosure years run from {known[0]} to {known[-1]}, so {start} to {known[0] - 1} is not in the answer."] if start and start < known[0] else []
    absent = [f"{company} {year}" for company in companies for year in (range(max(start, known[0]), known[-1] + 1) if start else years) if (company, year) not in table]
    if absent:
        gaps.append(f"INCOMPLETE: the source has no figures for {', '.join(absent)}.")
    return gaps


def flagged(extra: dict[str, Any], counts: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    """extra and counts together; an INCOMPLETE warning means the answer is not complete."""
    out = {**extra, **counts}
    if warnings:
        out["warnings"] = warnings
        out["complete"] = out["complete"] and not any(text.startswith("INCOMPLETE") for text in warnings)
    return out


def tidy(amount: float | None, places: int) -> float | int | None:
    return None if amount is None else round(amount, places) if places else round(amount)


def reliability_row(company: str, year: int, entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "company": company,
        "year": year,
        "minutes_without_power": tidy(entry["minutes_without_power"], 1),
        "unplanned_minutes": split(entry, "SAIDI", False),
        "planned_minutes": split(entry, "SAIDI", True),
        "power_cuts_per_customer": tidy(entry["power_cuts_per_customer"], 2),
        "unplanned_cuts_per_customer": split(entry, "SAIFI", False),
        "customers": tidy(entry["customers"], 0),
    }


def finance_row(company: str, year: int, entry: dict[str, Any]) -> dict[str, Any]:
    revenue, customers = entry["line_charge_revenue_nzd"], entry["customers"]
    return {
        "company": company,
        "year": year,
        **{key: tidy(entry[key], 0) for key in ("customers", "line_charge_revenue_nzd", "regulatory_profit_nzd", "asset_base_nzd",
                                               "capital_spending_nzd", "operating_spending_nzd", "line_length_km")},
        "return_on_investment_percent": None if entry["return_on_investment"] is None else round(100 * entry["return_on_investment"], 2),
        "line_charge_revenue_per_customer_nzd": round(revenue / customers) if revenue is not None and customers else None,
    }


def pick_years(table: dict[tuple[str, int], Any], year: int | None, start: int | None) -> list[int]:
    known = sorted({y for _, y in table})
    chosen = [y for y in known if y == year] if year else [y for y in known if y >= start] if start else known[-1:]
    if not chosen:
        raise SkillError(2, f"disclosure years run from {known[0]} to {known[-1]}")
    return chosen


def notes(extra: dict[str, Any], companies: list[str], *more: str) -> dict[str, Any]:
    changes = [CHANGES[name] for name in companies if name in CHANGES]
    extra["note"] = " ".join([YEAR_NOTE, *more, *(changes if len(companies) < 10 else [])])
    return extra


RELIABILITY_COLUMNS = ("company", "year", "minutes_without_power", "unplanned_minutes", "planned_minutes", "power_cuts_per_customer", "customers")
FINANCE_COLUMNS = ("company", "year", "customers", "line_charge_revenue_nzd", "line_charge_revenue_per_customer_nzd", "regulatory_profit_nzd",
                   "return_on_investment_percent", "asset_base_nzd")
RELIABILITY_TOTALS = ("customers", "minutes_without_power", "power_cuts_per_customer", "planned_minutes")
FINANCE_FIGURES = ("customers", "line_charge_revenue_nzd", "regulatory_profit_nzd", "asset_base_nzd", "capital_spending_nzd", "operating_spending_nzd",
                   "line_length_km", "return_on_investment_percent")
RELIABILITY_UNITS = "average per customer over the year: minutes without power (SAIDI) and number of power cuts (SAIFI)"
FINANCE_UNITS = "New Zealand dollars of the year; return is the post-tax return on the regulated asset base, including incentive and wash-up effects"
FINANCE_NOTE = "Revenue per customer averages homes and businesses together, so it is not a household's lines charge."


def cmd_reliability(args):
    table, extra = performance()
    companies = [one_of(args.company, {c for c, _ in table}, "lines company")] if args.company else sorted({c for c, _ in table})
    years = pick_years(table, args.year, args.start)
    warnings = year_gaps(table, companies, years, args.start)
    if args.by_cause:
        if not args.company:
            raise SkillError(2, "--by-cause needs --company")
        rows = []
        for year in years:
            if (companies[0], year) in table:
                causes, said = cause_rows(companies[0], year, table[companies[0], year])
                rows += causes
                warnings += said
        columns = ("company", "year", "cause", "minutes", "power_cuts")
    else:
        rows = [reliability_row(c, y, table[c, y]) for c in companies for y in years if (c, y) in table]
        if not args.company:
            rows.sort(key=lambda r: (r["year"], -(r["unplanned_minutes"] or 0)))
        warnings += split_warning(rows, table) + blank_warning(rows, RELIABILITY_TOTALS)
        columns = RELIABILITY_COLUMNS
    extra["units"] = RELIABILITY_UNITS
    shown, counts = page(rows, None)
    return shown, flagged(notes(extra, companies, STORM_NOTE), counts, warnings), columns


def cmd_finances(args):
    table, extra = performance()
    companies = [one_of(args.company, {c for c, _ in table}, "lines company")] if args.company else sorted({c for c, _ in table})
    years = pick_years(table, args.year, args.start)
    rows = [finance_row(c, y, table[c, y]) for c in companies for y in years if (c, y) in table]
    extra["units"] = FINANCE_UNITS
    shown, counts = page(rows, None)
    warnings = year_gaps(table, companies, years, args.start) + blank_warning(rows, FINANCE_FIGURES)
    return shown, flagged(notes(extra, companies, FINANCE_NOTE), counts, warnings), FINANCE_COLUMNS


def cmd_compare(args):
    table, extra = performance()
    companies = list(dict.fromkeys(one_of(name, {c for c, _ in table}, "lines company") for name in args.companies))
    if len(companies) < 2:
        raise SkillError(2, "name at least two different companies")
    rows = []
    years = pick_years(table, args.year, args.start)
    for year in years:
        for company in companies:
            if (company, year) in table:
                entry = table[company, year]
                rows.append({**reliability_row(company, year, entry), **finance_row(company, year, entry)})
    extra["units"] = f"{RELIABILITY_UNITS}; {FINANCE_UNITS}"
    warnings = year_gaps(table, companies, years, args.start) + split_warning(rows, table) + blank_warning(rows, (*RELIABILITY_TOTALS, *FINANCE_FIGURES[1:]))
    shown, counts = page(rows, None)
    return shown, flagged(notes(extra, companies, STORM_NOTE, FINANCE_NOTE), counts, warnings), (
        "company", "year", "unplanned_minutes", "planned_minutes", "power_cuts_per_customer", "customers",
        "line_charge_revenue_per_customer_nzd", "return_on_investment_percent")


INTERRUPTION_COLUMNS = ("edb", "disc_yr", "interruption_identifier", "circuit_location", "feeder", "start_datetime", "end_datetime", "saidi_value",
                        "number_of_icps_interrupted", "icp_interruption_minutes", "planned_or_unplanned", "cause")


def stamp(raw: str, what: str) -> datetime | None:
    if raw in ("", "NA"):
        return None
    try:
        return datetime.strptime(raw, "%Y/%m/%d %H:%M:%S")
    except ValueError as exc:
        raise SkillError(6, f"schema failure: {what} is not a time: {raw!r}") from exc


def place(raw: str) -> str | None:
    """The published location without a leading house number."""
    return None if raw in ("", "NA") else re.sub(r"^\s*\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)?\s*,?\s+(?=[A-Za-z' ]+\b(?:road|rd|street|st|avenue|ave|drive|dr|lane|ln|place|pl|terrace|tce|highway|crescent|cres|way)\b)", "", raw, flags=re.I)


def number_events(rows: list[dict[str, str]]) -> dict[int, list[dict[str, str]]]:
    """Group one company's records into interruptions, and note each record's group under "event".

    One interruption can have a record for every feeder it reached, or for every group of customers switched back on.
    A few companies use an identifier again days or months later: a gap of more than a day starts another interruption.
    """
    same: dict[str, list[dict[str, str]]] = {}
    for position, row in enumerate(rows):
        name = row["interruption_identifier"]
        same.setdefault(f"#{position}" if name in ("", "NA") else f"={name}", []).append(row)
    events: dict[int, list[dict[str, str]]] = {}
    for members in same.values():
        timed = [(stamp(row["start_datetime"], "start time"), stamp(row["end_datetime"], "end time"), row) for row in members]
        timed.sort(key=lambda item: item[0] or datetime.max)
        until = None
        for begin, finish, row in timed:
            if until is None or (begin and begin - until > timedelta(days=1)):
                events[len(events)] = []
            until = max(moment for moment in (until, begin, finish, datetime.min) if moment)
            row["event"] = len(events) - 1
            events[len(events) - 1].append(row)
    return events


def together(values: list[str]) -> str | None:
    return "; ".join(dict.fromkeys(text for text in values if text not in ("", "NA"))) or None


def total(rows: list[dict[str, str]], column: str, what: str) -> float | None:
    """The sum over an interruption's records, or None when any of them is blank."""
    parts = [value(row[column], what) for row in rows]
    return None if None in parts else sum(parts)


def interruption(company: str, rows: list[dict[str, str]], whole: list[dict[str, str]]) -> dict[str, Any]:
    begins = [stamp(row["start_datetime"], "start time") for row in rows]
    ends = [stamp(row["end_datetime"], "end time") for row in rows]
    return {
        "company": company,
        "interruption_id": together([rows[0]["interruption_identifier"]]),
        "start": None if None in begins else min(begins).isoformat(sep=" ", timespec="minutes"),
        "end": None if None in ends else max(ends).isoformat(sep=" ", timespec="minutes"),
        "feeder": together([row["feeder"] for row in rows]),
        "location": together([place(row["circuit_location"]) or "" for row in rows]),
        "type": together([row["planned_or_unplanned"] for row in rows]),
        "cause": together([row["cause"] for row in rows]),
        "customers_affected": tidy(total(rows, "number_of_icps_interrupted", "customers"), 0),
        "customer_minutes_lost": tidy(total(rows, "icp_interruption_minutes", "minutes"), 0),
        "minutes_added_to_company_average": tidy(total(rows, "saidi_value", "SAIDI"), 3),
        "records": len(rows),
        "records_in_whole_interruption": len(whole),
        "whole_interruption_customer_minutes": tidy(total(whole, "icp_interruption_minutes", "minutes"), 0),
    }


def cmd_interruptions(args):
    if args.start and args.end and args.start > args.end:
        raise SkillError(2, "--from must be on or before --to")
    _url, extra, body = download("interruptions")
    wanted = {"planned": "Planned", "unplanned": "Unplanned"}.get(args.type)
    found: dict[str, list[dict[str, str]]] = {}
    known: set[int] = set()
    for row in stream(body, "interruptions file", INTERRUPTION_COLUMNS):
        found.setdefault(row["edb"], []).append(row)
        known.add(int(number(row["disc_yr"], "year")))
    oldest, newest = min(known), max(known)
    company = one_of(args.company, found, "lines company")
    mine = found[company]
    events = number_events(mine)
    disclosed = sorted({int(number(row["disc_yr"], "year")) for row in mine})
    if args.feeder:
        if not any(fold(args.feeder) in fold(row["feeder"]) for row in mine):
            names = sorted({row["feeder"] for row in mine})
            raise SkillError(2, f"no {company} feeder contains {args.feeder!r}. Examples: {'; '.join(names[:15])}. Try --location with a road or place")
        mine = [row for row in mine if fold(args.feeder) in fold(row["feeder"])]
    if args.cause:
        cause = one_of(args.cause, {row["cause"] for rows in found.values() for row in rows}, "cause")
        mine = [row for row in mine if row["cause"] == cause]
    if args.location:
        mine = [row for row in mine if fold(args.location) in fold(row["circuit_location"])]
    matching: dict[int, list[dict[str, str]]] = {}
    undated = 0
    for row in mine:
        begin, finish = stamp(row["start_datetime"], "start time"), stamp(row["end_datetime"], "end time")
        if wanted and row["planned_or_unplanned"] != wanted:
            continue
        if begin and ((args.start and begin.date().isoformat() < args.start) or (args.end and begin.date().isoformat() > args.end)):
            continue
        if not begin and (args.start or args.end):
            # Without a start time it cannot be placed in the range, unless it was over before the range began.
            undated += not (args.start and finish and finish.date().isoformat() < args.start)
            continue
        matching.setdefault(row["event"], []).append(row)
    rows = [interruption(company, members, events[event]) for event, members in matching.items()]
    order = (lambda r: r["start"] or "") if args.sort == "newest" else (lambda r: -1 if r["customer_minutes_lost"] is None else r["customer_minutes_lost"])
    rows.sort(key=order, reverse=True)
    shown, counts = page(rows, args.limit)
    extra.update(
        latest_data=f"{newest}-03-31",
        units="customers are connections; times are New Zealand local time as published",
        note=f"High-voltage interruptions the company disclosed for the years to 31 March {oldest} to {newest}. A fault on the low-voltage line to a few houses is not listed. "
             "One interruption can have several records, for its feeders or for customers switched back on at different times; its figures are the sum of them, "
             "so a customer cut off twice counts twice.",
    )
    partial = sum(row["records"] < row["records_in_whole_interruption"] for row in rows)
    if partial:
        extra["partly_matching"] = (f"{partial} of the {len(rows)} interruptions also have records that do not match the filters. Their figures and order here cover "
                                    "the matching records only; whole_interruption_customer_minutes covers them all.")
    causes: dict[str, int] = {}
    for row in rows:
        for cause in row["cause"].split("; ") if row["cause"] else ["not stated"]:
            causes[cause] = causes.get(cause, 0) + 1
    # A disclosure year runs from 1 April to 31 March.
    first, last = f"{oldest - 1}-04-01", f"{newest}-03-31"
    warnings = []
    if (args.start and args.start > last) or (args.end and args.end < first):
        # The file also holds a few interruptions dated just outside its own years.
        strays = f" It also holds {len(rows)} matching interruption(s) dated then, which are not a full list." if rows else ""
        warnings.append(f"INCOMPLETE: the interruptions are disclosed for {first} to {last}, which does not cover the time asked for "
                        f"({f'from {args.start}' if args.start else ''}{' ' if args.start and args.end else ''}{f'to {args.end}' if args.end else ''}).{strays}")
    elif (args.start and args.start < first) or (args.end and args.end > last):
        warnings.append(f"INCOMPLETE: the disclosed interruptions cover {first} to {last}, so part of the range asked for "
                        f"({args.start or first} to {args.end or last}) is not covered.")
    absent = [str(year) for year in range(oldest, newest + 1) if year not in disclosed
              and (not args.end or args.end >= f"{year - 1}-04-01") and (not args.start or args.start <= f"{year}-03-31")]
    if absent:
        warnings.append(f"INCOMPLETE: the source has no {company} interruptions for the year(s) to 31 March {', '.join(absent)}.")
    if undated:
        warnings.append(f"INCOMPLETE: {undated} matching {company} interruption(s) have no start time in the source, so they are left out and may "
                        "belong to the dates asked for. Run without --from and --to to see them.")
    blanks = [f"{name} for {empty}" for name in ("start", "end", "customers_affected", "customer_minutes_lost", "minutes_added_to_company_average")
              if (empty := sum(row[name] is None for row in rows))]
    if blanks:
        warnings.append(f"INCOMPLETE: of the {len(rows)} matching interruptions, the source gives no {'; no '.join(blanks)}. Null is unknown, not zero.")
        if args.sort == "largest" and any(row["customer_minutes_lost"] is None for row in rows):
            warnings.append("INCOMPLETE: interruptions with unknown customer minutes cannot be ranked, so they are listed last and any of them could be the largest.")
    extra["count_by_cause"] = dict(sorted(causes.items(), key=lambda item: -item[1]))
    several = sum("; " in (row["cause"] or "") for row in rows)
    if several:
        extra["count_by_cause_note"] = f"{several} of the {len(rows)} interruptions have records with different causes and count once under each, so the counts add up to more than the total."
    if not rows:
        extra["empty_note"] = f"No disclosed {company} interruption matches. This does not prove there was no power cut."
    return shown, flagged(extra, counts, warnings), (
        "interruption_id", "start", "end", "feeder", "location", "type", "cause", "customers_affected", "customer_minutes_lost",
        *(("records", "records_in_whole_interruption", "whole_interruption_customer_minutes") if partial else ()))


FEEDER_MEASURES = {"minutes": "SAIDI", "cuts": "SAIFI", "customer-impact": "Customer impact"}
FEEDER_COLUMNS = ("edb", "disc_yr", "table_description", "rank", "feeder", "table_value", "number_of_unplanned_interruptions", "most_common_cause",
                  "circuit_length_of_feeder", "number_of_icps", "subnetwork")


def cmd_worst_feeders(args):
    _url, extra, body = download("feeders")
    raw = list(stream(body, "worst feeders file", FEEDER_COLUMNS))
    company = one_of(args.company, {row["edb"] for row in raw}, "lines company")
    years = sorted({int(number(row["disc_yr"], "year")) for row in raw})
    year = args.year or years[-1]
    if year not in years:
        raise SkillError(2, f"worst feeders are published for {', '.join(map(str, years))}")
    if not {row["table_description"] for row in raw} >= set(FEEDER_MEASURES.values()):
        raise SkillError(6, "schema failure: worst feeder measures changed")
    rows = []
    for row in raw:
        if row["edb"] != company or int(row["disc_yr"]) != year or row["table_description"] != FEEDER_MEASURES[args.measure]:
            continue
        rows.append({
            "company": company,
            "year": year,
            "area": None if row["subnetwork"] == "NA" else row["subnetwork"],
            "rank": int(number(row["rank"], "rank")) if row["rank"] not in ("", "NA") else None,
            "feeder": row["feeder"],
            "value": tidy(value(row["table_value"], "feeder value"), 3),
            "unplanned_interruptions": tidy(value(row["number_of_unplanned_interruptions"], "interruptions"), 0),
            "most_common_cause": None if row["most_common_cause"] in ("", "NA") else row["most_common_cause"],
            "customers": tidy(value(row["number_of_icps"], "customers"), 0),
            "length_km": tidy(value(row["circuit_length_of_feeder"], "length"), 1),
        })
    rows.sort(key=lambda r: (r["area"] or "", r["rank"] if r["rank"] is not None else 9999))
    shown, counts = page(rows, args.limit)
    extra["latest_data"] = f"{years[-1]}-03-31"
    extra["units"] = {"minutes": "minutes the feeder added to the company's average customer (SAIDI)",
                      "cuts": "power cuts the feeder added to the company's average customer (SAIFI)",
                      "customer-impact": "customer impact as each company's disclosure defines it"}[args.measure]
    gaps = [f"{name} for {empty}" for name in ("rank", "value", "unplanned_interruptions", "most_common_cause", "customers", "length_km")
            if (empty := sum(row[name] is None for row in rows))]
    warnings = [f"INCOMPLETE: of the {len(rows)} feeders, the source gives no {'; no '.join(gaps)}."] if gaps else []
    if not rows:
        own = sorted({int(row["disc_yr"]) for row in raw if row["edb"] == company and row["table_description"] == FEEDER_MEASURES[args.measure]})
        warnings.append(f"INCOMPLETE: the source has no worst-feeder list from {company} for {year} on this measure, so this does not say it had none. "
                        f"It has {', '.join(map(str, own)) or 'no year'}.")
    return shown, flagged(notes(extra, [company], "Unplanned interruptions only. Companies with several areas rank each one separately."), counts, warnings), (
        "area", "rank", "feeder", "value", "unplanned_interruptions", "most_common_cause", "customers", "length_km")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="NZ electricity lines companies: reliability, interruptions, worst feeders and finances")
    sub = parser.add_subparsers(dest="command", required=True)

    def years(item):
        group = item.add_mutually_exclusive_group()
        group.add_argument("--year", type=positive, help="year to 31 March, 2015 onwards; default the newest")
        group.add_argument("--from", dest="start", type=positive, help="every year from this one")

    item = sub.add_parser("reliability", help="minutes without power and power cuts per customer")
    item.add_argument("--company", help="default: all 29, worst first")
    item.add_argument("--by-cause", action="store_true", help="split one company's minutes by cause")
    years(item)
    item.set_defaults(func=cmd_reliability)
    item = sub.add_parser("finances", help="revenue, profit, return, spending and customers")
    item.add_argument("--company")
    years(item)
    item.set_defaults(func=cmd_finances)
    item = sub.add_parser("compare", help="two or more companies side by side")
    item.add_argument("companies", nargs="+", metavar="COMPANY")
    years(item)
    item.set_defaults(func=cmd_compare)
    item = sub.add_parser("interruptions", help="individual past power cuts since April 2024")
    item.add_argument("--company", required=True)
    item.add_argument("--feeder", help="words in the feeder name")
    item.add_argument("--location", help="words in the published location, such as a road")
    item.add_argument("--cause", help="e.g. Vegetation, Lightning, 'Defective equipment'")
    item.add_argument("--type", choices=("planned", "unplanned"))
    item.add_argument("--from", dest="start", type=day, help="YYYY-MM-DD")
    item.add_argument("--to", dest="end", type=day, help="YYYY-MM-DD")
    item.add_argument("--sort", choices=("newest", "largest"), default="newest", help="largest means most customer minutes lost")
    item.add_argument("--limit", type=positive, default=25)
    item.set_defaults(func=cmd_interruptions)
    item = sub.add_parser("worst-feeders", help="the lines that failed customers most")
    item.add_argument("--company", required=True)
    item.add_argument("--year", type=positive)
    item.add_argument("--measure", choices=FEEDER_MEASURES, default="minutes")
    item.add_argument("--limit", type=positive, default=20)
    item.set_defaults(func=cmd_worst_feeders)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run("nz-lines-companies", build_parser(), argv, PAGE, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
