#!/usr/bin/env python3
"""How much carbon New Zealand's forests took up, and how much deforestation gave off, in national accounting."""
from __future__ import annotations

import re
import sys

import commission
import figures
from common import Answer, InputError, Parser, SourceError, plain, run

PUBLISHER = "Climate Change Commission (NZ)"
LICENCE = "CC BY 4.0"
# Each flow: what it is, then where its measured and projected rows are, as (figure title, indicator, series label) patterns.
FLOWS = {
    "net": ("Net total for the forests counted towards the emissions targets: afforestation and reforestation plus deforestation",
            (r"^removals by accounting method", None, r"^target accounting \(forests\)"),
            (r"^progress indicators dashboard for forest", r"^net emissions from forests, target accounting", r"projections$")),
    "planting": ("Land becoming forest (afforestation and reforestation), target accounting",
                 (r"^net emissions from afforestation and reforestation", None, r"^actual$"),
                 (r"^net emissions from afforestation and reforestation", None, r"projections$|plan")),
    "deforestation": ("Land ceasing to be forest (deforestation), target accounting",
                      (r"^net emissions from deforestation", None, r"^actual$"),
                      (r"^net emissions from deforestation", None, r"projections$|plan")),
    "inventory": ("All land use, land-use change and forestry (LULUCF) in the national greenhouse gas inventory",
                  (r"^removals by accounting method", None, r"^ghg inventory \(lulucf\)"), None),
}


def find(series: list[figures.Series], pattern) -> figures.Series | None:
    title, indicator, label = pattern
    found = [s for s in series if re.search(title, plain(s.title)) and (indicator is None or re.search(indicator, plain(s.indicator))) and re.search(label, plain(s.label))]
    return found[0] if len(found) == 1 else None


def load() -> tuple[commission.Report, str, dict[str, tuple[figures.Series, figures.Series | None]], list[str]]:
    report, book, retrieved_at = commission.monitoring_workbook()
    year = int(re.match(r"\d{4}", report.title)[0])
    series = []
    for name in book.names:
        if re.match(r"techannex|chapter 11\b", plain(name)):
            series += figures.read(name, book.rows(name), year)[0]
    flows, missing = {}, []
    for flow, (_, measured, projected) in FLOWS.items():
        actual = find(series, measured)
        if (actual is None or not actual.points or not actual.unit
                or any(not re.fullmatch(r"\d{4}", y) or int(y) > year for y in actual.points)):
            missing.append(f"{flow}: its table was not found in this year's workbook")
            continue
        flows[flow] = (actual, find(series, projected) if projected else None)
    if not flows:
        raise SourceError("none of the forest tables was found in the workbook")
    return report, retrieved_at, flows, missing


def record(flow: str, basis: str, series: figures.Series, year: str) -> dict:
    value = series.points[year]
    return {"year": int(year), "flow": flow, "description": FLOWS[flow][0], "basis": basis, "value": value, "unit": series.unit,
            "direction": "removed from the air" if value < 0 else "emitted" if value > 0 else "none", "published_label": series.label,
            "figure": series.figure, "sheet": series.sheet, "row": series.row}


def removals(args) -> Answer:
    if args.year is not None and (args.since is not None or args.until is not None):
        raise InputError("use --year, or --from and --to, not both")
    if None not in (args.since, args.until) and args.since > args.until:
        raise InputError("--from is after --to")
    report, retrieved_at, flows, missing = load()
    warnings = list(report.notes)
    wanted = [args.flow] if args.flow else list(FLOWS)
    if args.flow and args.flow not in flows:
        raise SourceError(missing[0] if len(missing) == 1 else f"the table for {args.flow} was not found")
    latest_measurement = max(max(actual.points) for actual, _ in flows.values())
    newest = max(flows[args.flow][0].points) if args.flow else latest_measurement
    if args.flow:
        missing = []
    chosen = args.year is not None or args.since is not None or args.until is not None
    results = []
    for flow in wanted:
        if flow not in flows:
            continue
        actual, projected = flows[flow]
        points = [("measured", actual, year) for year in actual.points]
        if actual.blanks or max(actual.points) < latest_measurement:
            missing.append(f"{flow}: incomplete measured series, latest readable year {max(actual.points)}")
        if args.projections and FLOWS[flow][2]:
            if not projected or not projected.unit or not projected.points:
                missing.append(f"{flow}: projection table missing or unreadable")
                projected = None
            elif projected.blanks:
                missing.append(f"{flow}: unreadable projection cells")
        if args.projections and projected:
            # A projected line starts at the last measured year so that the chart joins up. Those points are not forecasts.
            points += [("projected", projected, year) for year in projected.points if year > latest_measurement]
        for basis, series, year in points:
            if chosen:
                if args.year is not None and int(year) != args.year or args.since is not None and int(year) < args.since or args.until is not None and int(year) > args.until:
                    continue
            elif basis == "measured" and year != newest:
                continue
            results.append(record(flow, basis, series, year))
        if not any(row["flow"] == flow for row in results):
            warnings.append(f"{flow}: measured figures cover {min(actual.points)} to {max(actual.points)}" + (
                "; add --projections for later years." if projected and not args.projections else "."))
    results.sort(key=lambda row: (row["year"], list(FLOWS).index(row["flow"])))
    if any(row["basis"] == "projected" for row in results):
        warnings.append("Projected rows are Government projections, not measurements.")
    return Answer(report.workbook, results, retrieved_at=retrieved_at, latest_data=newest, warnings=warnings, skipped=missing,
                  latest_data_meaning="newest calendar year with a measured figure", sign="negative values are carbon removed from the air; positive values are emissions", **report.about())


def build() -> Parser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("removals", help="yearly forest removals and deforestation emissions (newest measured year by default)")
    command.add_argument("--flow", choices=list(FLOWS), help="one flow: " + "; ".join(f"{name} = {about[0]}" for name, about in FLOWS.items()))
    command.add_argument("--year", type=int, help="one calendar year")
    command.add_argument("--from", dest="since", type=int, metavar="YEAR")
    command.add_argument("--to", dest="until", type=int, metavar="YEAR")
    command.add_argument("--projections", action="store_true", help="also give Government projections for years after the newest measured one")
    command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    command.set_defaults(handler=removals)
    return parser


def show(row: dict) -> str:
    return f"{row['year']}  {row['flow']:<13} {row['value']:>9.3f} {row['unit']} ({row['basis']}, {row['direction']})  {row['description']}"


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, publisher=PUBLISHER, licence=LICENCE, source_url=commission.MONITORING, show=show)


if __name__ == "__main__":
    raise SystemExit(main())
