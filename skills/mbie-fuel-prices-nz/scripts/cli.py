#!/usr/bin/env python3
"""MBIE weekly fuel prices, what they are made of, and national fuel stocks."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from support import ArgumentParser, SkillError, day, decode, fetch, fold, iso_date, number, page, positive, read_csv, run

PRICES = "https://www.mbie.govt.nz/assets/Data-Files/Energy/Weekly-fuel-price-monitoring/weekly-table.csv"
STOCK_BASE = "https://catalogue.data.govt.nz/dataset/536383ca-3907-491e-89d7-ca307cb74db7/resource/"
STOCKS = {
    "petrol": ("63734dc7-9837-4c9b-9f8c-2410db36b26f/download/petrol-days-of-supply.csv", ("PETROL",)),
    "diesel": ("8ebf7a57-5a79-4b82-b18f-ba8799de7d0c/download/diesel-days-of-supply.csv", ("DIESEL",)),
    "jet": ("584b6119-6282-4de0-8462-1e784fb3c2ef/download/jetfuel-days-of-supply.csv", ("JET", "JETFUEL", "JET FUEL")),
}
HOSTS = ("www.mbie.govt.nz", "catalogue.data.govt.nz")
PUBLISHER = "Ministry of Business, Innovation and Employment"
LICENCE = "CC BY 4.0"
COLUMNS = ("Week", "Date", "Fuel", "Variable", "Value", "Unit", "Status")
FUELS = {"petrol": "Regular Petrol", "premium": "Premium Petrol 95R", "diesel": "Diesel"}
PARTS = ("Importer cost", "Importer margin", "Taxes", "ETS", "GST")
RETAIL = "Adjusted retail price"
VARIABLES = {
    "price": RETAIL,
    "board-price": "Board price",
    "importer-cost": "Importer cost",
    "margin": "Importer margin",
    "margin-trend": "Importer margin trend",
    "tax": "Taxes",
    "ets": "ETS",
    "gst": "GST",
    "price-before-tax": "Price excluding tax",
}
STALE_DAYS = 21
NOTE = (
    "National weekly average, not a pump price. Recent weeks are provisional and can be revised. "
    "Importer margin is what is left for the fuel companies and stations after fuel cost and tax; it is not profit. "
    "Diesel tax leaves out road user charges, which drivers pay separately."
)


def today_nz():
    return datetime.now(ZoneInfo("Pacific/Auckland")).date()


def aged(latest: str) -> dict[str, Any]:
    age = (today_nz() - datetime.fromisoformat(latest).date()).days
    extra: dict[str, Any] = {"latest_data": latest, "data_age_days": age}
    if age > STALE_DAYS:
        extra["stale_warning"] = f"The newest figures are {age} days old; this source normally updates weekly."
    return extra


def load_prices() -> tuple[dict[tuple[str, str], dict[str, dict[str, Any]]], dict[str, Any]]:
    """{(date, fuel): {variable: {value, status}}}"""
    table: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for row in read_csv(decode(fetch(PRICES, HOSTS), "MBIE weekly table"), "MBIE weekly table", COLUMNS):
        if row["Fuel"] not in FUELS.values():
            continue
        if row["Unit"] != "NZD c/L":
            raise SkillError(6, f"schema failure: fuel price unit changed to {row['Unit']!r}")
        cell = {"value": round(number(row["Value"], row["Variable"]), 1), "raw": number(row["Value"], row["Variable"]), "status": row["Status"]}
        table.setdefault((iso_date(row["Date"], "Date"), row["Fuel"]), {})[row["Variable"]] = cell
    if {fuel for _, fuel in table} != set(FUELS.values()):
        raise SkillError(6, "schema failure: MBIE fuel names changed")
    return table, aged(max(date for date, _ in table))


def breakdown_row(date: str, fuel: str, cells: dict[str, dict[str, Any]]) -> dict[str, Any]:
    missing = [name for name in (RETAIL, "Price excluding tax", *PARTS) if name not in cells]
    if missing:
        raise SkillError(6, f"schema failure: no {', '.join(missing)} for {fuel} on {date}")
    taxes = sum(cells[name]["raw"] for name in ("Taxes", "ETS", "GST"))
    if abs(cells["Price excluding tax"]["raw"] + taxes - cells[RETAIL]["raw"]) > 0.5:
        raise SkillError(6, f"schema failure: tax and before-tax price no longer add up for {fuel} on {date}")
    gap = cells[RETAIL]["raw"] - sum(cells[name]["raw"] for name in PARTS)
    return {
        "week_ending": date,
        "fuel": fuel,
        "price": cells[RETAIL]["value"],
        "importer_cost": cells["Importer cost"]["value"],
        "importer_margin": cells["Importer margin"]["value"],
        "fuel_taxes": cells["Taxes"]["value"],
        "ets": cells["ETS"]["value"],
        "gst": cells["GST"]["value"],
        "taxes_ets_gst_total": round(taxes, 1),
        "taxes_ets_gst_percent": round(100 * taxes / cells[RETAIL]["raw"], 1),
        "difference": round(gap, 1) + 0.0,
        "status": cells[RETAIL]["status"],
    }


BREAKDOWN_COLUMNS = (
    "week_ending", "fuel", "price", "importer_cost", "importer_margin", "fuel_taxes", "ets", "gst",
    "taxes_ets_gst_percent", "difference", "status",
)
EARLY_NOTE = (
    "Before 2010 MBIE's published margin does not exactly fill the gap between cost and price. "
    "'difference' is what is left over, in cents per litre."
)


def price_meta(extra: dict[str, Any]) -> dict[str, Any]:
    return {**extra, "source_url": PRICES, "units": "NZ cents per litre; price is MBIE's adjusted retail price including GST", "note": NOTE}


def skipped_weeks(held, start: str | None = None, end: str | None = None) -> list[str]:
    """Weekly dates the source jumps over: more than seven days between two of its dates."""
    dates = [datetime.fromisoformat(text).date() for text in sorted(held)]
    missing = []
    for before, after in zip(dates, dates[1:]):
        due = before + timedelta(days=7)
        while due < after:
            missing.append(due.isoformat())
            due += timedelta(days=7)
    return [text for text in missing if (not start or text >= start) and (not end or text <= end)]


def weeks_absent(dates, every) -> list[str]:
    """Weekly figures one stock file lacks, up to the newest date in any file.

    The weekly figures share a weekday. Extra midweek ones do not stand in for them, but one dated a day or two either side does.
    """
    held = [datetime.fromisoformat(text).date() for text in sorted(dates)]
    days = [datetime.fromisoformat(text).date() for text in sorted(every)]
    usual = Counter(day.weekday() for day in days).most_common(1)[0][0]
    due, missing = held[0] + timedelta(days=(usual - held[0].weekday()) % 7), []
    # The newest week may itself be dated a day or two early in the file that has it.
    while due <= days[-1] + timedelta(days=2):
        if not any(abs((day - due).days) <= 2 for day in held):
            missing.append(due.isoformat())
        due += timedelta(days=7)
    return missing


def cmd_breakdown(args):
    table, extra = load_prices()
    dates = sorted({date for date, _ in table})
    if args.date and not dates[0] <= args.date <= dates[-1]:
        raise SkillError(2, f"prices run from {dates[0]} to {dates[-1]}")
    chosen = max(date for date in dates if date <= args.date) if args.date else dates[-1]
    fuels = [FUELS[args.fuel]] if args.fuel else list(FUELS.values())
    rows = [breakdown_row(chosen, fuel, table.get((chosen, fuel), {})) for fuel in fuels]
    if args.date and args.date != chosen:
        extra["date_note"] = f"MBIE publishes one figure a week; the latest at {args.date} is for {chosen}."
        if skipped_weeks(dates, chosen, args.date):
            extra["warnings"] = [f"INCOMPLETE: the source has no prices for the week of {args.date}; these are for {chosen}."]
    if any(abs(row["difference"]) > 0.5 for row in rows):
        extra["parts_note"] = EARLY_NOTE
    return rows, price_meta(extra), BREAKDOWN_COLUMNS


def cmd_history(args):
    if args.start and args.end and args.start > args.end:
        raise SkillError(2, "--from must be on or before --to")
    table, extra = load_prices()
    fuel, variable = FUELS[args.fuel], VARIABLES[args.variable]
    series = []
    for (date, name), cells in sorted(table.items()):
        if name != fuel or (args.start and date < args.start) or (args.end and date > args.end):
            continue
        if variable not in cells:
            raise SkillError(6, f"schema failure: no {variable} for {fuel} on {date}")
        series.append((date, cells[variable]))
    if not series:
        raise SkillError(2, f"no weeks in that range; prices run from {min(table)[0]} to {max(table)[0]}")
    if args.by == "year":
        groups: dict[str, list[float]] = {}
        for date, cell in series:
            groups.setdefault(date[:4], []).append(cell["raw"])
        rows = [
            {"year": year, "fuel": fuel, "variable": variable, "average": round(sum(v) / len(v), 1), "lowest": round(min(v), 1),
             "highest": round(max(v), 1), "weeks": len(v)}
            for year, v in groups.items()
        ]
        columns = ("year", "fuel", "variable", "average", "lowest", "highest", "weeks")
        extra["yearly_note"] = "Simple average of the weeks in the range; a year with fewer than 52 weeks is a part year."
    else:
        rows = [{"week_ending": date, "fuel": fuel, "variable": variable, "value": cell["value"], "status": cell["status"]} for date, cell in series]
        columns = ("week_ending", "fuel", "variable", "value", "status")
    # Newest last, and a limit keeps the newest rows.
    kept, counts = page(rows[::-1], args.limit)
    held = sorted(date for date, name in table if name == fuel)
    week, warnings = timedelta(days=6), []
    # Weeks are dated by their last day, so a range may reach six days past either end.
    if (args.start and args.start < (datetime.fromisoformat(held[0]) - week).date().isoformat()) or (args.end and args.end > (datetime.fromisoformat(held[-1]) + week).date().isoformat()):
        warnings.append(f"INCOMPLETE: {fuel} prices run from {held[0]} to {held[-1]}, so part of the range asked for is not in the answer.")
    absent = skipped_weeks(held, args.start, args.end)
    if absent:
        warnings.append(f"INCOMPLETE: the source has no {fuel} prices for {len(absent)} week(s) in this range, first {absent[0]}, last {absent[-1]}.")
    if warnings:
        extra["warnings"] = warnings
        counts["complete"] = False
    return kept[::-1], {**price_meta(extra), **counts}, columns


def stock_file(fuel: str) -> list[dict[str, str]]:
    rows = read_csv(decode(fetch(STOCK_BASE + STOCKS[fuel][0], HOSTS), f"{fuel} stock file"), f"{fuel} stock file", ("DATE", "STOCK CATEGORY"))
    if not any((row["DATE"] or "").strip() for row in rows):
        raise SkillError(6, f"the {fuel} stock file has no dated rows")
    return rows


def dated(week: str, every) -> str:
    """The date the files that have this week gave it, which can be a day or two off the usual one."""
    due = datetime.fromisoformat(week).date()
    return max((text for text in every if abs((datetime.fromisoformat(text).date() - due).days) <= 2), default=week)


def cmd_stocks(args):
    if args.start and args.start > today_nz().isoformat():
        raise SkillError(2, "--from is in the future")
    rows, held = [], {}
    for fuel in [args.fuel] if args.fuel else list(STOCKS):
        value_names, raw = STOCKS[fuel][1], stock_file(fuel)
        value_column = next((name for name in raw[0] if name and fold(name).replace(" ", "") in [fold(v).replace(" ", "") for v in value_names]), None)
        if value_column is None:
            raise SkillError(6, f"schema failure: {fuel} stock file has no days-of-supply column")
        by_date: dict[str, dict[str, float]] = {}
        for row in raw:
            if not (row["DATE"] or "").strip():
                continue
            by_date.setdefault(iso_date(row["DATE"], "DATE"), {})[row["STOCK CATEGORY"].strip()] = number(row[value_column], "days of supply")
        wanted = ("In-country", "On water within EEZ", "On water outside EEZ")
        newest = max(by_date)
        held[fuel] = set(by_date)
        for date, cells in sorted(by_date.items()):
            if (date < args.start) if args.start else (date != newest):
                continue
            if set(cells) != set(wanted):
                raise SkillError(6, f"schema failure: {fuel} stock categories changed on {date}: {', '.join(cells)}")
            rows.append({"date": date, "fuel": fuel, "in_country_days": cells[wanted[0]], "on_water_near_nz_days": cells[wanted[1]],
                         "on_water_further_away_days": cells[wanted[2]], "total_days": round(sum(cells.values()), 1)})
    if not rows:
        raise SkillError(2, f"no stock figures from {args.start}; the newest are for {max(max(dates) for dates in held.values())}")
    # Each fuel is its own file, so one can be behind the others or miss a week. The source also adds
    # midweek figures for some weeks; a fuel without one of those has not missed a week.
    warnings, unread = [], []
    every = set().union(*held.values())
    # A week missing at the end of one file only shows against the others, so they are read even for one fuel.
    for fuel in [name for name in STOCKS if name not in held]:
        try:
            every |= {iso_date(row["DATE"], "DATE") for row in stock_file(fuel) if (row["DATE"] or "").strip()}
        except SkillError:
            unread.append(fuel)
    newest = max(every)
    for fuel, dates in held.items():
        first, last = min(dates), max(dates)
        since = args.start or (datetime.fromisoformat(last) - timedelta(days=6)).date().isoformat()
        absent = [week for week in weeks_absent(dates, every) if dated(week, every) >= since]
        if absent:
            use = "" if args.start else f" The {fuel} row here is for {last}."
            warnings.append(f"INCOMPLETE: the source has no {fuel} figures for {len(absent)} week(s), about {absent[0]}{f' to {absent[-1]}' if len(absent) > 1 else ''}.{use}")
        elif args.start and last < args.start:
            warnings.append(f"INCOMPLETE: the newest {fuel} figures are for {last}, before {args.start}, so {fuel} is not in the answer.")
        elif last != newest:
            warnings.append(f"The newest {fuel} figures are for {last}; another fuel has figures for {newest}.")
        if args.start and args.start < first:
            warnings.append(f"INCOMPLETE: {fuel} stock figures start on {first}, so the time from {args.start} is not in the answer.")
    extra = aged(min(max(r["date"] for r in rows if r["fuel"] == fuel) for fuel in {r["fuel"] for r in rows}))
    extra["complete"] = False if any(text.startswith("INCOMPLETE") for text in warnings) else None if unread else True
    if unread:
        warnings.append(f"The {' and '.join(unread)} stock file could not be read, so a newer week missing from the {args.fuel} file would not show here.")
    if warnings:
        extra["warnings"] = warnings
    extra.update(
        source_url="https://catalogue.data.govt.nz/dataset/weekly-fuel-stock-updates",
        units="days of supply",
        note="'Near NZ' means on ships inside the exclusive economic zone. The total adds the three published figures.",
    )
    return rows, extra, ("date", "fuel", "in_country_days", "on_water_near_nz_days", "on_water_further_away_days", "total_days")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="MBIE weekly fuel prices, what they are made of, and national fuel stocks")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("latest", "newest weekly price and its parts, by fuel"), ("breakdown", "price and its parts for the week at a date")):
        item = sub.add_parser(name, help=text)
        item.add_argument("--fuel", choices=FUELS, help="default: all three")
        if name == "breakdown":
            item.add_argument("--date", type=day, required=True, help="YYYY-MM-DD, from 2004-04-23")
        else:
            item.set_defaults(date=None)
        item.add_argument("--json", action="store_true")
        item.set_defaults(func=cmd_breakdown)
    item = sub.add_parser("history", help="one price part over time, by week or year")
    item.add_argument("--fuel", choices=FUELS, required=True)
    item.add_argument("--variable", choices=VARIABLES, default="price")
    item.add_argument("--from", dest="start", type=day, help="YYYY-MM-DD")
    item.add_argument("--to", dest="end", type=day, help="YYYY-MM-DD")
    item.add_argument("--by", choices=("week", "year"), default="week")
    item.add_argument("--limit", type=positive, default=60, help="newest rows to keep (default 60)")
    item.add_argument("--json", action="store_true")
    item.set_defaults(func=cmd_history)
    item = sub.add_parser("stocks", help="days of petrol, diesel and jet fuel in and on the way to New Zealand")
    item.add_argument("--fuel", choices=STOCKS, help="default: all three")
    item.add_argument("--from", dest="start", type=day, help="YYYY-MM-DD; default is the newest week only")
    item.add_argument("--json", action="store_true")
    item.set_defaults(func=cmd_stocks)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run("mbie-fuel-prices-nz", build_parser(), argv, PRICES, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
