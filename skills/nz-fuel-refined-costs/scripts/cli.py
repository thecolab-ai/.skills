#!/usr/bin/env python3
"""Daily refined fuel cost estimates and average pump prices, from the Commerce Commission."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

import support
from support import ArgumentParser, SkillError, changed, day, number, plain, positive, run, tidy
from workbook import Workbook

PAGE = "https://www.comcom.govt.nz/regulated-industries/fuel/quarterly-monitoring-reports/"
NAME = "nz-fuel-refined-costs"
SHEET = "Fuel_Price_Monitoring_Data"
COLUMNS = ("DATE", "FUEL_TYPE", "REFINED_COSTS", "RETAIL_PRICES_AVG")
FUELS = {"91": "91", "95": "95", "diesel": "Diesel"}
ORDER = list(FUELS.values())
UNITS = ("NZ cents per litre. Both figures include fuel excise, ETS and 15% GST. The refined cost covers refining, shipping and insurance "
         "but not terminal, storage or trucking costs.")
NOTE = "The gap between the two is not profit: it also covers storage, distribution, station costs and discounts. Prices and costs can be revised."
CREDITS = "Retail prices: Gaspy. Refined cost inputs credited by the Commission: S&P Global Energy, Envisory, Worldscale, Baltic Exchange."
STALE_DAYS = 45


def named_date(url: str) -> date | None:
    found = re.search(r"(\d{1,2})-([A-Za-z]+)-(\d{4})\.[a-z]+$", url)
    try:
        return datetime.strptime(" ".join(found.groups()), "%d %B %Y").date() if found else None
    except ValueError:
        return None


def newest(urls: list[str]) -> str | None:
    return max(urls, key=lambda url: named_date(url) or date.min) if urls else None


def notice(page_html: str) -> str | None:
    """What the page says about when the series is next published or whether it is ending."""
    for paragraph in re.findall(r"<p\b[^>]*>(.*?)</p>", page_html, re.S):
        text = plain(paragraph)
        if re.search(r"next report will be|publication cadence|no longer (?:be )?publish|discontinu|final report", text, re.I) and len(text) < 800:
            found = [part for part in re.split(r"(?<=\.)\s+", text) if re.search(r"next report|cadence|no longer|discontinu|final report", part, re.I)]
            return " ".join(found)
    return None


def records() -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    page_html = support.fetch_page(PAGE, "uel price monitoring")
    url = newest(support.links(page_html, PAGE, r"(?i)/Fuel-price-monitoring[^/]*\.xlsx$"))
    said = notice(page_html)
    if not url:
        raise changed(f"the page no longer links a fuel price monitoring workbook{'. It says: ' + said if said else ''}")
    body, retrieved = support.fetch_file(url, NAME)
    today = support.today()
    rows, skipped, seen = [], [], {}
    for raw in Workbook(body, "the monitoring workbook").table(SHEET, COLUMNS):
        try:
            when = datetime.strptime((raw["DATE"] or "").strip(), "%d/%m/%Y").date()
        except ValueError:
            when = None
        fuel = FUELS.get((raw["FUEL_TYPE"] or "").strip().casefold())
        cost, price = number(raw["REFINED_COSTS"]), number(raw["RETAIL_PRICES_AVG"])
        if not when or when > today or not fuel or (cost is None and price is None) or any(v is not None and not 0 < v < 2000 for v in (cost, price)):
            skipped.append(f"row {raw['_row']}")
            continue
        row = {"date": when.isoformat(), "fuel": fuel, "refined_cost_cents_per_litre": tidy(cost), "retail_price_cents_per_litre": tidy(price)}
        if seen.setdefault((when, fuel), row) != row:
            raise changed(f"the workbook has two different figures for {fuel} on {when}")
        if seen[when, fuel] is row:
            rows.append(row)
    if not rows:
        raise changed("the workbook has no readable daily figures")
    rows.sort(key=lambda row: (row["date"], ORDER.index(row["fuel"])))
    report = newest(support.links(page_html, PAGE, r"(?i)/Fuel-price-monitoring-\d[^/]*\.pdf$"))
    extra = {"source_url": url, "source_page": PAGE, "retrieved_at": retrieved, "latest_data": rows[-1]["date"], "units": UNITS,
             "explanatory_report": report, "publication_notice": said, "data_credits": CREDITS, "note": NOTE}
    return rows, extra, skipped


def cmd_prices(args):
    rows, extra, skipped = records()
    first, last = rows[0]["date"], rows[-1]["date"]
    if args.date and (args.start or args.end):
        raise SkillError(2, "use --date for one day, or --from and --to for a period")
    start, end = (args.date, args.date) if args.date else (args.start, args.end)
    if start and end and start > end:
        raise SkillError(2, f"--from {start} is after --to {end}")
    warnings = []
    if (start and start.isoformat() > last) or (end and end.isoformat() < first):
        raise SkillError(2, f"the published figures run from {first} to {last}, so there is nothing yet for the dates asked"
                            if start and start.isoformat() > last else f"the published figures start on {first}")
    if start and start.isoformat() < first:
        warnings.append(f"INCOMPLETE: the figures start on {first}, later than the start asked for.")
    if end and end.isoformat() > last:
        warnings.append(f"INCOMPLETE: the figures end on {last}, earlier than the end asked for.")
    if not start and not end:
        start = end = date.fromisoformat(last)
    fuels = [FUELS[args.fuel]] if args.fuel else ORDER
    low, high = (start.isoformat() if start else first), (end.isoformat() if end else last)
    low, high = max(low, first), min(high, last)
    wanted = [row for row in rows if low <= row["date"] <= high and row["fuel"] in fuels]
    have = {(row["date"], row["fuel"]) for row in wanted}
    span = (date.fromisoformat(high) - date.fromisoformat(low)).days + 1
    gaps = [f"{when} {fuel}" for offset in range(span) for fuel in fuels
            if ((when := (date.fromisoformat(low) + timedelta(days=offset)).isoformat()), fuel) not in have]
    if gaps:
        warnings.append(f"INCOMPLETE: the source has no figure for {len(gaps)} day(s): {', '.join(gaps[:6])}{' ...' if len(gaps) > 6 else ''}")
    blank = sum(None in row.values() for row in wanted)
    if blank:
        warnings.append(f"INCOMPLETE: {blank} record(s) have only one of the two figures.")
    age = (support.today() - date.fromisoformat(last)).days
    if age > STALE_DAYS:
        warnings.append(f"STALE: the newest figure is {age} days old. The Commission may have stopped or paused this series.")
    shown, counts = support.page(wanted, args.limit)
    counts["complete"] = counts["complete"] and not any(text.startswith("INCOMPLETE") for text in warnings)
    extra.update(counts, period_available=f"{first} to {last}")
    return shown, support.finish(extra, warnings, skipped), ("date", "fuel", "refined_cost_cents_per_litre", "retail_price_cents_per_litre")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prices = commands.add_parser("prices", help="daily refined cost and average pump price; the newest day unless dates are given")
    prices.add_argument("--fuel", type=str.lower, choices=tuple(FUELS), help="91, 95 or diesel (default: all three)")
    prices.add_argument("--date", type=day, help="one day, YYYY-MM-DD")
    prices.add_argument("--from", dest="start", type=day, help="first day, YYYY-MM-DD")
    prices.add_argument("--to", dest="end", type=day, help="last day, YYYY-MM-DD")
    prices.add_argument("--limit", type=positive, help="most rows to return, oldest first (default: all)")
    prices.add_argument("--json", action="store_true", help="machine-readable output")
    prices.set_defaults(func=cmd_prices)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
