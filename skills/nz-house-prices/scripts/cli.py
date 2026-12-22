#!/usr/bin/env python3
"""Official New Zealand house sale prices, sales counts and house price index."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from typing import Any

import workbook
from provenance import error_envelope, provenance, result_envelope
from workbook import AREA_TYPES, INDEX_COLUMNS, PAGE_URL, SERIES, SourceChanged, annual_change, fold, nzfetch, read_sheet, year_before

PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (from council and LINZ valuation records)"
LICENCE = "CC BY 4.0"
QUARTILES = {
    "all": "all homes",
    "1": "lowest-value quarter of homes",
    "2": "second-lowest quarter of homes",
    "3": "second-highest quarter of homes",
    "4": "highest-value quarter of homes",
}
STALE_AFTER_MONTHS = 5


class InputError(ValueError):
    """Bad arguments, reported as a JSON error when --json is used."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def month(value: str) -> str:
    if not re.fullmatch(r"(19|20)\d{2}-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError("must be YYYY-MM")
    return value


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    price = commands.add_parser("price", help="median and quartile sale prices with the number of sales")
    index = commands.add_parser("index", help="house price index, which adjusts for the mix of homes sold")
    for child in (price, index):
        child.add_argument("--area", action="append", required=True, help="area name; repeat to compare areas")
        child.add_argument("--area-type", choices=AREA_TYPES, help="use when a name matches several kinds of area")
        child.add_argument("--from", dest="from_", type=month, metavar="YYYY-MM", help="first period (default: latest only)")
        child.add_argument("--to", type=month, metavar="YYYY-MM", help="last period")
    price.add_argument("--rolling", type=int, choices=(1, 3, 12), default=12, help="months in each figure (default 12)")
    index.add_argument("--rolling", type=int, choices=(1, 3), default=3, help="months in each figure (default 3)")
    index.add_argument("--quartile", choices=QUARTILES, default="all", help="1 is the lowest-value quarter of homes, 4 the highest")
    areas = commands.add_parser("areas", help="list the areas the data covers")
    areas.add_argument("--query", default="", help="only names containing this text")
    areas.add_argument("--area-type", choices=AREA_TYPES)
    for child in (price, index, areas):
        child.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def short_name(name: str) -> str:
    return re.sub(r" (district|city)$", "", fold(name))


def match_areas(wanted: str, known: set[tuple[str, str]]) -> list[tuple[str, str]]:
    """Full or short name. 'Wellington' is both a region and a city, so it returns both."""
    target = "new zealand" if fold(wanted) in {"nz", "national"} else fold(wanted)
    found = sorted(key for key in known if target in {fold(key[1]), short_name(key[1])})
    if found:
        return found
    near = sorted({name for _type, name in known if target and target in fold(name)})
    hint = f" Did you mean: {', '.join(near[:8])}?" if near else " Use the areas command to list names."
    raise InputError(f"unknown area '{wanted}'.{hint}")


def month_number(value: str) -> int:
    return int(value[:4]) * 12 + int(value[5:]) - 1


def month_label(value: str) -> str:
    return date.fromisoformat(value + "-01").strftime("%B %Y")


def period_fields(period: str, months: int) -> dict[str, Any]:
    """The source labels a rolling figure with its last month."""
    year, last = map(int, period.split("-"))
    first_index = year * 12 + last - months
    first = f"{first_index // 12}-{first_index % 12 + 1:02d}"
    if months == 1:
        text = f"sales agreed in {month_label(period)}"
    else:
        text = f"sales agreed in the {months} months from {month_label(first)} to {month_label(period)}"
    return {"period": period, "period_start": first, "period_months": months, "period_description": text}


def month_ranges(months: list[int], step: int = 1) -> str:
    """Months counted from year 0, as "2020-03, 2020-05 to 2020-08"."""
    runs: list[list[int]] = []
    for value in months:
        if runs and value == runs[-1][1] + step:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    text = [" to ".join(f"{m // 12}-{m % 12 + 1:02d}" for m in dict.fromkeys(run)) for run in runs]
    return ", ".join(text[:12]) + (f" and {len(text) - 12} more gaps" if len(text) > 12 else "")


def select(args: argparse.Namespace, rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], str, list[str]]:
    """Filter to the requested areas and periods, failing on anything that does not exist."""
    type_name = AREA_TYPES.get(args.area_type or "")
    known = {(row["area_type"], row["area"]) for row in rows if not type_name or row["area_type"] == type_name}
    first, latest = min(row["period"] for row in rows), max(row["period"] for row in rows)
    if args.from_ and args.to and args.from_ > args.to:
        raise InputError("--from must not be after --to")
    if (args.from_ and args.from_ > latest) or (args.to and args.to < first):
        raise InputError(f"the data covers {first} to {latest} only")
    warnings = []
    wanted: list[tuple[str, str]] = []
    for name in args.area:
        matches = match_areas(name, known)
        if len(matches) > 1:
            listed = "; ".join(f"{area} ({kind})" for kind, area in matches)
            warnings.append(f"'{name}' matches {len(matches)} areas and all are returned: {listed}. Say which one a figure is for.")
        wanted += [match for match in matches if match not in wanted]
    start = args.from_ or (first if args.to else latest)
    end = args.to or latest
    chosen = []
    for key in wanted:
        found = [row for row in rows if (row["area_type"], row["area"]) == key and start <= row["period"] <= end]
        if not found:
            warnings.append(f"The source has no figure for {key[1]} ({key[0]}) between {start} and {end}.")
        else:
            held = {month_number(row["period"]) for row in found}
            span = range(month_number(max(start, first)), month_number(min(end, latest)) + 1)
            if gaps := [value for value in span if value not in held]:
                warnings.append(f"INCOMPLETE: the source has no row for {key[1]} ({key[0]}) for {len(gaps)} of the {len(span)} periods asked for: "
                                f"{month_ranges(gaps)}. That does not mean no sales, so don't add up or average the rest as if it were complete.")
        chosen += sorted(found, key=lambda row: row["period"])
    if (args.from_ and args.from_ < first) or (args.to and args.to > latest):
        warnings.append(f"Partial: the data covers {first} to {latest}, so part of the requested period is missing.")
    today = date.today()
    age = today.year * 12 + today.month - int(latest[:4]) * 12 - int(latest[5:])
    if age > STALE_AFTER_MONTHS:
        warnings.append(f"Stale: the latest figures are for {latest}, {age} months ago. The source normally updates monthly.")
    return chosen, latest, warnings


def missing_counts(records: list[dict[str, Any]]) -> list[str]:
    blank = sum(record["sales_count"] is None for record in records)
    return [f"INCOMPLETE: sales_count is null in {blank} of {len(records)} rows because the source leaves it out. Null is not zero."] if blank else []


def price_records(args: argparse.Namespace, path) -> tuple[list[dict[str, Any]], str, list[str]]:
    rows = [row for row in read_sheet(path, "Sales") if row["stat_type"] == SERIES[args.rolling]]
    chosen, latest, warnings = select(args, rows)
    records = [
        {
            "area": row["area"],
            "area_type": row["area_type"],
            **period_fields(row["period"], args.rolling),
            "sales_count": row["residential_sales"],
            "median_sale_price_nzd": row["median_sale_price"],
            "lower_quartile_sale_price_nzd": row["lower_quartile_sale_price"],
            "upper_quartile_sale_price_nzd": row["upper_quartile_sale_price"],
        }
        for row in chosen
    ]
    warnings += missing_counts(records)
    if any(record["median_sale_price_nzd"] is None for record in records):
        warnings.append("Prices are null where the source leaves them out, which it does below 50 sales. Null is not zero.")
    if len({record["period"] for record in records}) > 1:
        warnings.append(
            "Medians also move when the mix of homes sold changes. The source suggests its house price index for long-term comparisons."
        )
    return records, latest, warnings


def index_records(args: argparse.Namespace, path) -> tuple[list[dict[str, Any]], str, list[str]]:
    index, change, sales = INDEX_COLUMNS[args.quartile]
    rows = [row for row in read_sheet(path, "House Price Index") if row["stat_type"] == SERIES[args.rolling]]
    chosen, latest, warnings = select(args, rows)
    by_key = {(row["area_type"], row["area"], row["period"]): row for row in rows}
    records = []
    for row in chosen:
        previous = by_key.get((row["area_type"], row["area"], year_before(row["period"])), {})
        percent, basis = annual_change(row[change], row[index], previous.get(index))
        records.append(
            {
                "area": row["area"],
                "area_type": row["area_type"],
                **period_fields(row["period"], args.rolling),
                "homes": QUARTILES[args.quartile],
                "house_price_index": row[index],
                "annual_change_percent": percent,
                "annual_change_basis": basis,
                "sales_count": row[sales],
            }
        )
    warnings += missing_counts(records)
    if any(record["house_price_index"] is None for record in records):
        warnings.append("Some index values are null because the source leaves them out. Null is not zero.")
    if any(record["annual_change_percent"] is None for record in records):
        warnings.append("Annual change is null where the source has no index for the same period a year earlier.")
    if any(record["annual_change_basis"] == "calculated" for record in records):
        warnings.append(
            "The source leaves annual change blank when prices fell. Those rows are marked 'calculated': "
            "the index against its own value a year earlier, which is how the published figures work out."
        )
    return records, latest, warnings


FIGURES = {
    "price": {
        "median_sale_price_nzd": "median: half of the homes sold went for more, half for less (NZD)",
        "lower_quartile_sale_price_nzd": "lower quartile: a quarter of sales were below this (NZD)",
        "upper_quartile_sale_price_nzd": "upper quartile: a quarter of sales were above this (NZD)",
        "sales_count": "count of residential sales in the period, not a price",
    },
    "index": {
        "house_price_index": "index, not dollars: price change within an area since 2018, about 1000 in 2018",
        "annual_change_percent": "change in the index from a year earlier (percent); annual_change_basis says published or calculated",
        "sales_count": "count of sales the index is based on",
    },
}


def run(args: argparse.Namespace) -> dict[str, Any]:
    path, url, retrieved_at = workbook.get_workbook()
    if args.command == "areas":
        type_name = AREA_TYPES.get(args.area_type or "")
        latest_by_area: dict[tuple[str, str], str] = {}
        for row in read_sheet(path, "Sales"):
            key = (row["area_type"], row["area"])
            latest_by_area[key] = max(row["period"], latest_by_area.get(key, ""))
        records = [
            {"area": name, "area_type": kind, "latest_period": period}
            for (kind, name), period in sorted(latest_by_area.items())
            if (not type_name or kind == type_name) and fold(args.query) in fold(name)
        ]
        latest, warnings = max(latest_by_area.values()), []
    else:
        records, latest, warnings = (price_records if args.command == "price" else index_records)(args, path)
    meta: dict[str, Any] = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest, retrieved_at=retrieved_at)
    meta["source_page"] = PAGE_URL
    meta["returned"] = len(records)
    if args.command in FIGURES:
        meta["figures"] = FIGURES[args.command]
        warnings.append("The source revises the whole history each month, so don't mix figures from different downloads.")
    meta["warnings"] = warnings
    return result_envelope(records, meta)


def money(value: Any) -> str:
    return "not published" if value is None else f"${value:,.0f}"


def print_human(command: str, payload: dict[str, Any]) -> None:
    for row in payload["results"]:
        if command == "areas":
            print(f"{row['area']} ({row['area_type']}), data to {row['latest_period']}")
        elif command == "price":
            sales = "number of sales not published" if row["sales_count"] is None else f"{row['sales_count']:,} sales"
            print(
                f"{row['area']} ({row['area_type']}), {row['period_description']}: median {money(row['median_sale_price_nzd'])}, "
                f"lower quartile {money(row['lower_quartile_sale_price_nzd'])}, "
                f"upper quartile {money(row['upper_quartile_sale_price_nzd'])}, {sales}"
            )
        else:
            change, basis = row["annual_change_percent"], row["annual_change_basis"]
            change_text = "unknown" if change is None else f"{change}% ({basis})"
            print(
                f"{row['area']} ({row['area_type']}), {row['homes']}, {row['period_description']}: "
                f"index {row['house_price_index'] if row['house_price_index'] is not None else 'not published'}, "
                f"annual change {change_text}"
            )
    meta = payload["meta"]
    if not payload["results"]:
        print("No matching figures.")
    for warning in meta["warnings"]:
        print(f"Note: {warning}")
    print(f"Source: {meta['source_url']}\nData to {meta['latest_data']}; retrieved {meta['retrieved_at']}; {meta['licence']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        payload = run(args)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: {exc}"
        retry_after = getattr(exc, "retry_after", None)
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, f"source schema changed: {exc}"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except SourceChanged as exc:
        code, message = 6, f"source schema changed: {exc}"
    except OSError as exc:
        code, message = 5, f"could not store or read the cached workbook: {exc}"
    else:
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print_human(args.command, payload)
        return 0
    if "--json" in argv:
        meta = provenance(PAGE_URL, PUBLISHER)
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-house-prices: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
