#!/usr/bin/env python3
"""Read EECA's Energy End Use Database: yearly NZ energy use by sector, fuel, technology and end use."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from base import Changed, Invalid, Parser, Source, choose, cut, left_out, links, main as start, paging, plain

HOME = "https://www.eeca.govt.nz/insights/data-tools/energy-end-use-database/"
SOURCE = Source("Energy Efficiency and Conservation Authority (EECA)", HOME,
                "Creative Commons Attribution 4.0 New Zealand, as stated on the database page")
VALUE = "EnergyValue (Terajoules - TJ)"
# output name: (column in the file, option)
FIELDS = {"sector_group": ("SectorGroup", "--sector-group"), "sector": ("Sector", "--sector"),
          "fuel_group": ("FuelGroup", "--fuel-group"), "fuel": ("Fuel", "--fuel"),
          "technology_group": ("TechnologyGroup", "--technology-group"), "technology": ("Technology", "--technology"),
          "end_use_group": ("EnduseGroup", "--end-use-group"), "end_use": ("EndUse", "--end-use"),
          "transport": ("Transport", "--transport")}
COLUMNS = {column for column, _ in FIELDS.values()} | {"SectorANZSIC", VALUE, "PeriodEndDate"}
NOTE = ("National yearly estimates of delivered energy that EECA models from MBIE energy balances. Not meter readings. "
        "null means EECA's file says NULL: a figure or label it does not give, which is not zero.")


def find_file(page):
    files = [url for url, _ in links(page, HOME) if re.search(r"/EEUD-Data[^/]*\.csv$", url, re.I)]
    if len(set(files)) != 1:
        raise Changed(f"expected one EEUD data CSV on the database page, found {len(set(files))}")
    return files[0]


def edition(page):
    """The newest release note, for example 1.5 and 18 June 2026, or nulls when the page has none."""
    found = re.search(r"Version (\d+(?:\.\d+)+)\b.*?Released on (?:the )?(\d{1,2})(?:st|nd|rd|th)?(?: of)? ([A-Z][a-z]+ \d{4})", plain(page))
    if not found:
        return {"edition": None, "released": None}
    return {"edition": found[1], "released": datetime.strptime(f"{found[2]} {found[3]}", "%d %B %Y").date().isoformat()}


def label(value):
    value = " ".join(value.split())
    return None if value in ("", "NULL") else value


def read(body):
    """Every row of the file, and the ones that could not be read."""
    text = body.decode("utf-8-sig")
    table = csv.DictReader(io.StringIO(text, newline=""))
    if not COLUMNS <= set(table.fieldnames or []):
        raise Changed(f"columns missing from the CSV: {', '.join(sorted(COLUMNS - set(table.fieldnames or [])))}")
    rows, skipped = [], []
    for line in table:
        try:
            ends = datetime.strptime(line["PeriodEndDate"].strip(), "%d/%m/%Y").date()
            raw = line[VALUE].strip()
            amount = None if raw == "NULL" else Decimal(raw)
            if None in line or amount is not None and not amount.is_finite():
                raise ValueError
        except (ValueError, InvalidOperation, AttributeError):
            skipped.append({"line": table.line_num, "sector": line.get("Sector"), "reason": "unreadable date, value or number of columns"})
            continue
        row = {name: label(line[column]) for name, (column, _) in FIELDS.items()}
        row.update(anzsic=label(line["SectorANZSIC"]), energy_tj=None if amount is None else float(amount),
                   period_end=ends.isoformat(), year=ends.year, _amount=amount)
        rows.append(row)
    if not rows or len(skipped) > len(rows) // 10:
        raise Changed(f"{len(skipped)} rows unreadable, {len(rows)} readable")
    return rows, skipped


def load(source):
    page = source.page(HOME)
    rows, skipped = read(source.get(find_file(page)))
    return rows, {"unit": "TJ (terajoules)", "latest_data": max(r["period_end"] for r in rows), **edition(page),
                  "landing_page": HOME, "notice": NOTE, **left_out(skipped)}


def totals(rows, skipped):
    """Matching rows added up for each year. No total when a row of the file could not be read."""
    years = []
    for year in sorted({r["year"] for r in rows}):
        amounts = [r["_amount"] for r in rows if r["year"] == year]
        known = [a for a in amounts if a is not None]
        years.append({"year": year, "sum_tj": float(sum(known)) if known and not skipped else None,
                      "rows": len(amounts), "rows_without_a_figure": len(amounts) - len(known)})
    return years


def pick(rows, args, skipped):
    years = sorted({r["year"] for r in rows})
    if args.year == "all":
        wanted = years
    elif args.year is None:
        wanted = years[-1:]
    elif re.fullmatch(r"\d{4}", args.year) and int(args.year) in years:
        wanted = [int(args.year)]
    else:
        raise Invalid(f"no data for year {args.year!r}. Published years: {years[0]} to {years[-1]}, or all")
    used = {}
    for name in FIELDS:
        asked = getattr(args, name, None)
        if asked:
            used[name] = choose(asked, [r[name] for r in rows], name.replace("_", " "))
    rows = [r for r in rows if r["year"] in wanted and all(r[k] == v for k, v in used.items())]
    rows.sort(key=lambda r: (-r["year"], r["sector_group"] or "", r["sector"] or "", r["fuel"] or "", r["technology"] or "", r["end_use"] or ""))
    part, counts = cut(rows, args)
    shown = [{k: v for k, v in r.items() if k != "_amount"} for r in part]
    return shown, {"years": wanted, "filters": used, **counts, "totals_by_year": totals(rows, skipped),
                   "totals_note": "Added up by this tool from all matching rows, not published by EECA as a figure."}


def use(args, source):
    rows, extra = load(source)
    shown, found = pick(rows, args, extra["skipped_count"])
    return shown, {**found, **extra}


def electric(args, source):
    args.sector, args.fuel = "Road Transport", "Electricity"
    shown, extra = use(args, source)
    extra["notice"] = NOTE + (" Electricity used by road vehicles wherever they charge, at home, at work or in public. "
                              "It does not show what public chargers supplied.")
    return shown, extra


def labels(args, source):
    rows, extra = load(source)
    years = sorted({r["year"] for r in rows})
    out = [{"filter": option, "labels": sorted({r[name] for r in rows if r[name]})} for name, (_, option) in FIELDS.items()]
    return out, {"years": years, **extra}


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("use", help="energy use rows for a year, sector, fuel, technology or end use")
    for name, (_, option) in FIELDS.items():
        one.add_argument(option, dest=name, metavar="LABEL", help=f"published {name.replace('_', ' ')}, or a part of it that fits only one")
    one.set_defaults(call=use)
    two = sub.add_parser("electric-vehicles", help="electricity used by cars, vans, buses, trucks and motorcycles")
    two.set_defaults(call=electric)
    for command in (one, two):
        command.add_argument("--year", help="a published year, or all (default: the latest)")
        paging(command, 100)
    three = sub.add_parser("labels", help="every label and year that can be asked for")
    three.set_defaults(call=labels)
    for command in (one, two, three):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv=None):
    return start(argv, build, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main())
