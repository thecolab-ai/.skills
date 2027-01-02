#!/usr/bin/env python3
"""Boilers and fuel used for industrial and commercial heat, by New Zealand region and sector."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime

from base import Changed, Parser, Source, choose, cut, fold, left_out, links, main as start, paging, plain

PAGE = "https://www.eeca.govt.nz/insights/data-tools/regional-heat-demand-database/"
SOURCE = Source("Energy Efficiency and Conservation Authority (EECA)", PAGE, "Creative Commons Attribution 4.0 New Zealand")
FIRST = ["Region", "SectorGroup", "SiteCount", "BoilerCount", "DemandGWhTotal", "CapacityMWTotal"]
FEW = "≤2"
NOTE = ("Only sites that used fossil fuel for heat and had at least 500 kW of equipment, when the data was collected. Demand is fuel used in "
        "a year, not heat delivered. A region and sector with no record is not proof that there was no such site. ≤2 means EECA hides the count.")


def dataset(page):
    """The CSV on the page, with the page's own words on when the data was collected and released."""
    found = {url for url, _ in links(page, PAGE) if re.search(r"heat-demand[^/]*\.csv$", url, re.I)}
    if len(found) != 1:
        raise Changed(f"expected one data file on the page, found {len(found)}")
    text = plain(page)
    collected = re.search(r"Data was collected for [^.]+\.", text)
    releases = re.split(r"Version (?=\d)", text, maxsplit=2)
    release = re.match(r"(\d+\.\d+)\b.*?Released on the (\d{1,2})\w\w of ([A-Z][a-z]+ \d{4})", releases[1]) if len(releases) > 1 else None
    return found.pop(), {
        "data_collected": collected[0] if collected else None, "version": release[1] if release else None,
        "latest_data": datetime.strptime(f"{release[2]} {release[3]}", "%d %B %Y").date().isoformat() if release else None}


def number(text):
    if not re.fullmatch(r"\d+(\.\d+)?(E-?\d+)?", text):
        raise ValueError
    return float(text)


def count(text):
    if text != FEW and not text.isdecimal():
        raise ValueError
    return text if text == FEW else int(text)


def read(body):
    try:
        rows = iter(list(csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)))
    except csv.Error as exc:
        raise Changed(f"the CSV could not be read: {exc}") from exc
    heads = next(rows, [])
    fuels = [h.removesuffix("DemandGWh") for h in heads[len(FIRST)::2]]
    if heads[:len(FIRST)] != FIRST or not fuels or heads[len(FIRST):] != [f + part for f in fuels for part in ("DemandGWh", "CapacityMW")]:
        raise Changed("the data file has different columns")
    names = [re.sub(r"(?<=[a-z])(?=[A-Z])", " ", f) for f in fuels]
    out, skipped = [], []
    for line, row in enumerate(rows, 2):
        try:
            if len(row) != len(heads) or not row[0].strip() or not row[1].strip():
                raise ValueError
            values = [number(v) for v in row[4:]]
            out.append({"region": row[0].strip(), "sector": row[1].strip(), "sites": count(row[2]), "boilers": count(row[3]),
                        "fuel_demand_gwh_per_year": values[0], "installed_capacity_mw": values[1],
                        "fuels": {name: {"demand_gwh_per_year": values[2 + 2 * i], "capacity_mw": values[3 + 2 * i]} for i, name in enumerate(names)}})
        except ValueError:
            skipped.append({"record": " / ".join(row[:2]) or None, "reason": f"line {line} could not be read"})
    if not out or len(skipped) > max(1, len(out) // 5):
        raise Changed(f"the data file has {len(out)} readable and {len(skipped)} unreadable rows")
    return out, names, skipped


def pick(wanted, published, what):
    """As `choose`, but a label that starts with `wanted` beats one that has it further in: dairy, meat."""
    ahead = {p for p in published if fold(wanted) and fold(p).startswith(fold(wanted))}
    return ahead.pop() if len(ahead) == 1 else choose(wanted, published, what)


def find(args, source):
    url, about = dataset(source.page(PAGE))
    rows, fuels, skipped = read(source.get(url))
    used = {}
    for key in ("region", "sector"):
        wanted = getattr(args, key)
        if wanted is not None:
            used[key] = pick(wanted, [r[key] for r in rows], key)
    if args.fuel is not None:
        used["fuel"] = choose(args.fuel, fuels, "fuel")
    rows = [r for r in rows if all(r[k] == v for k, v in used.items() if k != "fuel")]
    if "fuel" in used:
        rows = [{**r, "fuels": {used["fuel"]: r["fuels"][used["fuel"]]}} for r in rows if any(r["fuels"][used["fuel"]].values())]
    part, counts = cut(rows, args)
    return part, {"source_url": url, "about": PAGE, "filters": used, **counts, **about, "notice": NOTE, **left_out(skipped)}


def labels(_args, source):
    url, about = dataset(source.page(PAGE))
    rows, fuels, skipped = read(source.get(url))
    return [{"regions": sorted({r["region"] for r in rows}), "sectors": sorted({r["sector"] for r in rows}), "fuels": fuels}], {
        "source_url": url, "about": PAGE, **about, **left_out(skipped)}


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("find", help="sites, boilers, fuel and capacity by region and sector")
    one.add_argument("--region", help="published region, or a part found in only one")
    one.add_argument("--sector", help="published sector, or a part found in only one")
    one.add_argument("--fuel", help="only places with equipment on this fuel, such as Coal")
    paging(one, 50, 500)
    one.add_argument("--json", action="store_true", help="machine-readable output")
    one.set_defaults(call=find)
    two = sub.add_parser("labels", help="the published regions, sectors and fuels")
    two.add_argument("--json", action="store_true", help="machine-readable output")
    two.set_defaults(call=labels)
    return parser


def main(argv=None):
    return start(argv, build, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main())
