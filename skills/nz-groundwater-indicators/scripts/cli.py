#!/usr/bin/env python3
"""National counts of groundwater sites over limits, outside natural ranges, or changing, from Stats NZ."""
from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from typing import Any

from statsnz import (
    ORIGIN, ArgumentParser, Page, SourceError, cell, choose, clean, decode, fold, indicator, load_file, meta_for, number, read_csv, result_envelope, run,
)

TOOL_URL = "https://www.stats.govt.nz/tools/environmental-indicators/"
FRESH_WATER = 1903
KINDS = {
    "mav": (r"maximum a\w+able value", r"maximum acceptable values", "maximum acceptable value (MAV) for drinking water"),
    "aesthetic": (r"aesthetic value", r"aesthetic values", "aesthetic value (taste, look, smell)"),
}
DIRECTIONS = ["Very likely increasing", "Likely increasing", "Indeterminate", "Likely decreasing", "Very likely decreasing"]
NOT_WATER_SAFETY = ("Monitored groundwater sites, not drinking water supplies. Stats NZ says these comparisons do not necessarily represent "
                    "the quality of New Zealand's drinking water sources.")


def name_key(name: str) -> str:
    """One spelling for the page's own variants, such as phosphorous, phosphorus and DRP."""
    key = fold(name).replace("phosphorous", "phosphorus").replace("nitrate nitrogen", "nitrate")
    return "dissolved reactive phosphorus" if key == "drp" else key


def split_label(label: str) -> tuple[str, int, int] | None:
    found = re.fullmatch(r"(.+?) \(([\d,]+) of ([\d,]+)\)", label)
    return (found.group(1), int(found.group(2).replace(",", "")), int(found.group(3).replace(",", ""))) if found else None


def limits(page: Page, caption: str) -> dict[str, tuple[str, str]]:
    """Published limit text and unit by measure, from the page's HTML table with this caption."""
    for table in re.findall(r"<table.*?</table>", page.text(), re.S):
        head = re.search(r"<caption.*?</caption>", table, re.S)
        if not head or not re.search(caption, clean(head.group()), re.I):
            continue
        out = {}
        for row in re.findall(r"<tr.*?</tr>", table, re.S):
            cells = [clean(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
            if len(cells) == 2 and cells[1] and "measure" not in cells[0].lower():
                value = cells[1]
                unit = "as stated" if re.search(r"[a-z°]", value.replace("to", "")) else "mg/L"
                out[name_key(cells[0].rstrip("*"))] = (value, unit)
        return out
    return {}


def filter_rows(rows: list[dict[str, Any]], wanted: str | None, url: str) -> list[dict[str, Any]]:
    if not wanted:
        return rows
    names = {name_key(r["measure"]): r["measure"] for r in rows}
    try:
        keys = choose(name_key(wanted) or wanted, names, "measure", url)
    except SourceError as exc:
        raise SourceError(2, f"this table has no measure {wanted!r}. It has: {', '.join(names.values())}", url) from exc
    return [r for r in rows if name_key(r["measure"]) in keys]


def finish(page: Page, rows: list[dict[str, Any]], period: str, skipped: list[str], url: str | None = None, retrieved: str | None = None,
           **extra: Any) -> dict[str, Any]:
    warnings = extra.pop("warnings", [])
    end = re.search(r"(\d{4})$", period)
    return result_envelope(rows, meta_for(
        url or page.url, retrieved or page.retrieved_at, f"March {end.group(1)}" if end else None, page=page, skipped=skipped, warnings=warnings,
        period=period, headline=page.headline(), notes=[NOT_WATER_SAFETY], **{"complete": True, **extra}))


def years(page: Page, pattern: str) -> str:
    """The published period in a chart heading, such as 2019–2024."""
    for block in page.blocks:
        heading = clean(block.get("GraphHeading"))
        if block.get("ClassName") == "GraphTableBlock" and re.search(pattern, heading, re.I):
            found = re.search(r"(20\d\d)\D(20\d\d)", heading)
            if found:
                return f"April {found.group(1)} to March {found.group(2)}"
    raise SourceError(6, "chart heading no longer states its period; the page has changed", page.url)


def load() -> Page:
    return indicator(FRESH_WATER, "Groundwater quality")


def by_measure(page: Page, pattern: str, skipped: list[str]) -> list[tuple[str, int, int, dict[str, Any]]]:
    """(measure, count, sites, {row label: percent}) from a table with one column per measure."""
    table = page.graph(pattern)
    out = []
    for index, label in enumerate(table[0][1:], 1):
        parts = split_label(label)
        values = {row[0]: number(row[index]) for row in table[1:]}
        if parts is None or None in values.values():
            skipped.append(f"column {label}")
            continue
        out.append((*parts, values))
    if not out:
        raise SourceError(6, "no measure in the chart table could be read; the page has changed", page.url)
    return out


def thresholds(args: argparse.Namespace) -> dict[str, Any]:
    page = load()
    pattern, caption, words = KINDS[args.kind]
    skipped: list[str] = []
    allowed = limits(page, caption)
    rows = []
    for name, count, sites, values in by_measure(page, pattern, skipped):
        limit, unit = allowed.get(name_key(name), (None, None))
        rows.append({"measure": name, "sites_exceeding": count, "sites_assessed": sites, "percent": next(iter(values.values())),
                     "limit_type": words, "limit": limit, "limit_unit": unit})
    rows = filter_rows(sorted(rows, key=lambda r: -r["percent"]), args.measure, page.url)
    return finish(page, rows, years(page, pattern), skipped, basis="highest sample at each site in the period; one sample over the limit counts")


def reference_ranges(args: argparse.Namespace) -> dict[str, Any]:
    page = load()
    skipped: list[str] = []
    allowed = limits(page, r"reference ranges")
    rows = []
    for name, count, sites, values in by_measure(page, r"reference range", skipped):
        above, below = (next((v for k, v in values.items() if w in k.lower()), None) for w in ("above", "below"))
        if above is None or below is None:
            raise SourceError(6, "reference range table has no above and below rows; the page has changed", page.url)
        limit, unit = allowed.get(name_key(name), (None, None))
        rows.append({"measure": name, "sites_outside": count, "sites_assessed": sites, "percent_above": above, "percent_below": below,
                     "percent_outside": None, "reference_range": limit, "range_unit": unit})
    # The chart leaves out nitrate, but the finding beside it states the count.
    charted = {name_key(r["measure"]): r for r in rows}
    said = re.search(r"outside reference ranges between.*?(?=Text alternative|$)", clean(page.text()), re.I)
    for percent, count, sites, name in re.findall(r"([\d.]+) percent of sites \(([\d,]+) of ([\d,]+)\) for ([A-Za-z. ]+?)(?= \d| less than|\.? *$)", said.group() if said else ""):
        row = charted.get(name_key(name))
        if row is None:
            limit, unit = allowed.get(name_key(name), (None, None))
            row = {"measure": name.strip().capitalize(), "sites_outside": int(count.replace(",", "")), "sites_assessed": int(sites.replace(",", "")),
                   "percent_above": None, "percent_below": None, "reference_range": limit, "range_unit": unit}
            rows.append(row)
        row["percent_outside"] = number(percent)
    if not any(name_key(r["measure"]) == "nitrate" for r in rows):
        if args.measure and name_key(args.measure) == "nitrate":
            raise SourceError(6, "cannot read the nitrate reference-range finding", page.url)
        skipped.append("nitrate reference-range finding")
    rows = filter_rows(sorted(rows, key=lambda r: -r["sites_outside"] / r["sites_assessed"]), args.measure, page.url)
    return finish(page, rows, years(page, r"reference range"), skipped, basis="median of samples at each site in the period")


def rates(args: argparse.Namespace) -> dict[str, Any]:
    page = load()
    table = page.graph(r"rate of change")
    if [fold(c) for c in table[0]] != ["measure", "min", "q1", "median", "q3", "max"]:
        raise SourceError(6, "rate of change table has new columns; the page has changed", page.url)
    skipped: list[str] = []
    rows = []
    for label, *raw in table[1:]:
        found = re.fullmatch(r"(.+?) \(([\d,]+)\)", label)
        values = [number(v) for v in raw]
        if not found or None in values:
            skipped.append(f"row {label}")
            continue
        rows.append({"measure": found.group(1), "sites_assessed": int(found.group(2).replace(",", "")), "unit": "percent change per year",
                     **dict(zip(("min", "lower_quartile", "median", "upper_quartile", "max"), values))})
    if not rows:
        raise SourceError(6, "no readable groundwater rates", page.url)
    return finish(page, filter_rows(rows, args.measure, page.url), years(page, r"rate of change"), skipped, basis="spread across sites, outliers removed by Stats NZ")


def trends(args: argparse.Namespace) -> dict[str, Any]:
    page = load()
    links = [urllib.parse.urljoin(ORIGIN, h) for h in re.findall(r'href="([^"]+\.csv)"', page.text()) if "trend-direction" in h.lower()]
    if len(set(links)) != 1:
        raise SourceError(6, "the page no longer links one trend direction CSV; it has changed", page.url)
    url = links[0]
    item = load_file(url)
    skipped: list[str] = []
    rows = []
    periods = set()
    for raw in read_csv(decode(item, url), url, ["period", "variable_name", "direction", "n", "percent", "variable_name_n_sites"], skipped):
        sites = re.search(r"\(([\d,]+)\)$", raw["variable_name_n_sites"])
        count, percent = number(raw["n"]), number(raw["percent"])
        if raw["direction"] not in DIRECTIONS or not sites or count is None or percent is None:
            skipped.append(" ".join(raw.values())[:80])
            continue
        periods.add(raw["period"])
        rows.append({"measure": raw["variable_name"], "direction": raw["direction"], "sites": count, "sites_assessed": int(sites.group(1).replace(",", "")), "percent": percent})
    if len(periods) != 1 or not re.fullmatch(r"20\d\d-20\d\d", next(iter(periods))):
        raise SourceError(6, "trend file no longer covers one period", url)
    rows = filter_rows(rows, args.measure, url)
    short = [m for m in dict.fromkeys(r["measure"] for r in rows) if sum(r["sites"] for r in rows if r["measure"] == m) != next(r["sites_assessed"] for r in rows if r["measure"] == m)]
    if args.direction:
        rows = [r for r in rows if r["direction"].lower().endswith(args.direction)]
    start, end = next(iter(periods)).split("-")
    warnings = [f"directions do not add up to the sites assessed for: {', '.join(short)}"] if short else []
    return finish(page, rows, f"April {start} to March {end}", skipped, url, item.retrieved_at, warnings=warnings, complete=not short)


def show(args: argparse.Namespace, payload: dict[str, Any]):
    meta = payload["meta"]
    yield f"Groundwater sites, {meta['period']}" + (f" ({meta['basis']})" if meta.get("basis") else "")
    for r in payload["results"]:
        if args.command == "thresholds":
            limit = f"limit {r['limit']}{' ' + r['limit_unit'] if r['limit_unit'] == 'mg/L' else ''}" if r["limit"] else "limit not given as text"
            yield f"  {r['measure']}: {cell(r['sites_exceeding'])} of {cell(r['sites_assessed'])} sites ({r['percent']}%) did not meet the {r['limit_type']}, {limit}"
        elif args.command == "reference-ranges":
            split = f"{r['percent_above']}% above, {r['percent_below']}% below" if r["percent_above"] is not None else f"{r['percent_outside']}%, no split published"
            yield f"  {r['measure']}: {cell(r['sites_outside'])} of {cell(r['sites_assessed'])} sites outside {r['reference_range'] or 'the range'} {r['range_unit'] or ''} ({split})"
        elif args.command == "trends":
            yield f"  {r['measure']}, {r['direction'].lower()}: {cell(r['sites'])} of {cell(r['sites_assessed'])} sites ({r['percent']}%)"
        else:
            yield (f"  {r['measure']} ({cell(r['sites_assessed'])} sites), {r['unit']}: median {r['median']}, middle half {r['lower_quartile']} to {r['upper_quartile']}, "
                   f"range {r['min']} to {r['max']}")


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    limit = sub.add_parser("thresholds", help="sites over a drinking water limit")
    limit.add_argument("--kind", choices=list(KINDS), default="mav")
    limit.set_defaults(run=thresholds)
    natural = sub.add_parser("reference-ranges", help="sites outside the natural range")
    natural.set_defaults(run=reference_ranges)
    trend = sub.add_parser("trends", help="sites by 20-year trend direction")
    trend.add_argument("--direction", choices=["increasing", "decreasing", "indeterminate"])
    trend.set_defaults(run=trends)
    rate = sub.add_parser("rates", help="yearly percent change across sites")
    rate.set_defaults(run=rates)
    for command in (limit, natural, trend, rate):
        command.add_argument("--measure", help="such as nitrate, 'E. coli' or arsenic")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, TOOL_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
