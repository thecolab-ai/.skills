#!/usr/bin/env python3
"""Air passengers arriving in and departing from New Zealand each day, as published by Customs."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timedelta

import customs
from pdf_text import PdfError, read_pdf

PAGE = customs.SITE + "/information-releases-and-legislation/statistics/passenger-statistics"
SPAN = re.compile(r"Air passenger arrivals and departures from (\d{1,2} [A-Z][a-z]+ \d{4}) to (\d{1,2} [A-Z][a-z]+ \d{4})\b.*", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
UNIT = "passengers"


def year(value: str) -> int:
    if not re.fullmatch(r"20\d\d", value):
        raise argparse.ArgumentTypeError("must be a year such as 2025")
    return int(value)


def reports(notes: list[str]) -> tuple[list[dict], list[str]]:
    """The yearly documents the page links, oldest first, and the links whose dates cannot be right."""
    page = customs.page(PAGE, "Passenger statistics")
    held, unread = {}, []
    for node in page.find("a"):
        text = customs.text_of(node)
        if not re.match(r"Air passenger arrivals and departures\b", text, re.I):
            continue
        match = SPAN.fullmatch(text)
        try:
            first, last = (datetime.strptime(part, "%d %B %Y").date() for part in (match.groups() if match else ("", "")))
        except ValueError:
            first = last = None
        if not first or first > last or first.year != last.year:
            unread.append(text)
            continue
        same = held.get(first.year)
        if same:
            notes.append(f"The page links two reports for {first.year}. The one that runs to {max(last, same['last'])} is used.")
        if not same or last > same["last"]:
            held[first.year] = {"first": first, "last": last, "url": customs.urljoin(PAGE, node.get("href"))}
    if not held:
        raise customs.Changed("the page no longer links a daily report for each year")
    if unread:
        notes.append(f"The dates of {len(unread)} linked report(s) cannot be read, so those reports were not opened: {'; '.join(unread)}.")
    return [held[at] for at in sorted(held)], unread


def absent(held: list[dict], unread: list[str], asked: str) -> ValueError:
    """No report covers the question. With an unread report, that is not known to be Customs' answer."""
    span = f"{held[0]['first']} to {held[-1]['last']}"
    if unread:
        return customs.Changed(f"no report that can be read covers {asked}, and the dates of a linked report cannot be read: {'; '.join(unread)}")
    if str(held[0]["first"])[:len(asked)] <= asked <= str(held[-1]["last"])[:len(asked)]:
        return customs.Changed(f"no linked report covers {asked} within the published span {span}")
    return customs.InputError(f"Customs has published {span}. {asked} is outside that, so there is no figure for it yet or at all")


def number(text: str) -> int:
    if not re.fullmatch(r"\d{1,3}(,\d{3})+|\d+", text):
        raise ValueError(text)
    return int(text.replace(",", ""))


def read(report: dict, notes: list[str]) -> dict:
    """One year's days and printed monthly totals, checked against each other."""
    data = customs.fetch(report["url"])
    try:
        pages = read_pdf(data)
        rows = [[customs.squash(text) for text, _ in row["cells"]] for page in pages for row in page["rows"]]
        unseen = [" | ".join(customs.squash(text) for text, _ in row["cells"]) for page in pages for row in page["rows"] if row["hidden"]]
        gaps = [str(page["page"]) for page in pages if page["unreadable"]]
        header = [[cell.casefold() for cell in row] for row in rows if row[0].casefold() == "date"]
        if not header or any(row != ["date", "arrival", "departure"] for row in header):
            raise customs.Changed("the report's table no longer has the columns Date, Arrival and Departure")
    except (PdfError, customs.Changed) as exc:
        error = customs.Changed(str(exc))
        error.url = report["url"]
        raise error from exc
    days, totals, bad = {}, {}, []
    for row in rows:
        total = re.fullmatch(r"([a-z]{3,9})\.? total", row[0].casefold())
        dated = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", row[0])
        if not total and not dated and not re.match(r"\d{1,2}/", row[0]):
            continue
        try:
            if " | ".join(row) in unseen:
                raise ValueError
            arrivals, departures = map(number, row[1:])
            if total:
                key, held = MONTHS.index(total[1][:3]) + 1, totals
            else:
                key, held = date(int(dated[3]), int(dated[2]), int(dated[1])), days
                if not report["first"] <= key <= report["last"]:
                    raise ValueError
            if key in held:
                held.pop(key)
                raise ValueError
            held[key] = (arrivals, departures)
        except (ValueError, TypeError):
            bad.append(" | ".join(row))
    if not days:
        error = customs.Changed("the report holds no days that can be read")
        error.url = report["url"]
        raise error
    label = report["first"].year
    if bad:
        notes.append(f"{len(bad)} row(s) of the {label} report could not be read and were left out: {'; '.join(bad[:5])}.")
    if gaps:
        notes.append(f"Page(s) {', '.join(gaps)} of the {label} report could not be read.")
    lines = [" ".join(row) for row in rows[:8]]
    stamp = next((line for line in lines if re.fullmatch(r"\d{1,2} [A-Za-z]+ \d{4}", line)), None)
    try:
        released = datetime.strptime(stamp or "", "%d %B %Y").date()
    except ValueError:
        released = None
    if released and released < report["last"]:
        notes.append(f"The {label} report prints the release date {stamp.title()}, before its last day. That looks like a misprint.")
    return {**report, "days": days, "totals": totals, "bad": bad, "partial": bool(bad or gaps), "released_printed": stamp}


def differs(report: dict, month: int) -> str | None:
    """How a month's printed total compares with its printed days."""
    held = [values for day, values in report["days"].items() if day.month == month]
    added = tuple(sum(column) for column in zip(*held)) if held else (0, 0)
    return None if report["totals"].get(month) in (None, added) else f"{added[0]:,} arrivals and {added[1]:,} departures"


def days(args):
    first, last = args.first, args.last or args.first
    if first > last:
        raise customs.InputError("the first date is after the last")
    notes: list[str] = []
    held, unread = reports(notes)
    start, end = held[0]["first"], held[-1]["last"]
    covering = [report for report in held if report["first"] <= last and first <= report["last"]]
    if not covering:
        raise absent(held, unread, str(first))
    read_in = [read(report, notes) for report in covering]
    wanted = [first + timedelta(n) for n in range((last - first).days + 1)]
    rows, missing, outside = [], [], []
    for day in wanted:
        report = next((r for r in read_in if day in r["days"]), None)
        if report:
            arrivals, departures = report["days"][day]
            rows.append({"date": day.isoformat(), "arrivals": arrivals, "departures": departures, "unit": UNIT, "report_url": report["url"]})
        else:
            (missing if any(r["first"] <= day <= r["last"] for r in read_in) else outside).append(day.isoformat())
    if missing:
        notes.append(f"{len(missing)} day(s) are missing from the report: {', '.join(missing[:10])}.")
    if outside:
        uncertain = unread or any(str(start) <= day <= str(end) for day in outside)
        notes.append(f"{len(outside)} day(s) asked for are not {'in a report that can be read' if uncertain else 'published'} "
                     f"({outside[0]} to {outside[-1]}). The reports read as covering {start} to {end}.")
    for month in sorted({day[:7] for day in (row["date"] for row in rows)}):
        report = next(r for r in read_in if r["first"].year == int(month[:4]))
        other = differs(report, int(month[5:]))
        if other:
            notes.append(f"{month}: the printed days add to {other}, not the printed total.")
    if not rows:
        raise customs.Changed(f"the report should hold {first}, but its row is missing or unreadable")
    facts = about(read_in, notes, bool(missing or outside))
    return customs.capped(rows, args.limit, facts), facts


def months(args):
    notes: list[str] = []
    held, unread = reports(notes)
    report = next((r for r in held if r["first"].year == args.year), None)
    if not report:
        raise absent(held, unread, str(args.year))
    report = read(report, notes)
    rows, missing = [], []
    for month in range(report["first"].month, report["last"].month + 1):
        name = f"{args.year}-{month:02d}"
        held_days = [day for day in report["days"] if day.month == month]
        if month not in report["totals"]:
            missing.append(name)
            continue
        arrivals, departures = report["totals"][month]
        other = differs(report, month)
        if other:
            notes.append(f"{name}: the printed days add to {other}, not the printed total.")
        rows.append({"month": name, "arrivals": arrivals, "departures": departures, "unit": UNIT, "days_listed": len(held_days),
                     "last_day_listed": max(held_days).isoformat() if held_days else None, "matches_daily_rows": other is None,
                     "report_url": report["url"]})
    if missing:
        notes.append(f"No readable monthly total is printed for {', '.join(missing)}.")
    if not rows:
        raise customs.Changed("the report prints no monthly totals that can be read")
    dates = (report["first"] + timedelta(n) for n in range((report["last"] - report["first"]).days + 1))
    gaps = [str(day) for day in dates if day not in report["days"]]
    if gaps:
        notes.append(f"Daily comparisons are incomplete. {len(gaps)} day(s) are missing: {', '.join(gaps[:10])}.")
    facts = about([report], notes, bool(missing or gaps))
    return customs.capped(rows, 12, facts), facts


def about(read_in: list[dict], notes: list[str], partial: bool) -> dict:
    notes.append("Customs may amend these numbers after release. It does not say when each day starts and ends.")
    return {"source_url": PAGE, "latest_data": max(max(r["days"]) for r in read_in).isoformat(),
            "reports": [{"url": r["url"], "covers": f"{r['first']} to {r['last']}", "released_printed": r["released_printed"]} for r in read_in],
            "skipped": sum(len(r["bad"]) for r in read_in), "partial": partial or any(r["partial"] for r in read_in), "notes": notes}


def show(row: dict) -> str:
    when = row.get("date") or f"{row['month']} ({row['days_listed']} days listed)"
    return f"{when}  {row['arrivals']:,} arrivals, {row['departures']:,} departures"


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    daily = sub.add_parser("days", help="one day, or each day of a span")
    daily.add_argument("first", type=customs.day, help="the day, or the first day (YYYY-MM-DD)")
    daily.add_argument("last", type=customs.day, nargs="?", help="the last day (YYYY-MM-DD)")
    daily.add_argument("--limit", type=customs.positive, default=400)
    daily.set_defaults(handler=days)
    monthly = sub.add_parser("months", help="the monthly totals printed for a year")
    monthly.add_argument("year", type=year)
    monthly.set_defaults(handler=months)
    for command in (daily, monthly):
        command.add_argument("--json", action="store_true")
    return customs.run(argv, parser, PAGE, show)


if __name__ == "__main__":
    raise SystemExit(main())
