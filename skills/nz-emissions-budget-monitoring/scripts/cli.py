#!/usr/bin/env python3
"""New Zealand's emissions budgets, emissions and progress indicators, as published in the Climate Change Commission's monitoring report."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date

import commission
import figures
from common import Answer, InputError, Parser, SourceError, fetch, number, plain, run, tidy
from xlsx import Workbook, as_date, column_number

PUBLISHER = "Climate Change Commission (NZ)"
LICENCE = "CC BY 4.0"
NEWEST = "newest period before the report came out, leaving out projections, intentions, budgets and targets"
STATS = {"publisher": "Stats NZ (customised report published by the Climate Change Commission)", "licence": "CC BY 4.0"}
KINDS = ("measured", "provisional", "projected", "intended", "budget-or-target", "unstated")


def kind(label: str) -> str:
    """What the row's own label says it is."""
    text = plain(label)
    if re.search(r"provisional", text):
        return "provisional"
    if re.search(r"projection|\bplan\b|\bpath\b|\bwam\b|feasible|emissions (low|high)$", text):
        return "projected"
    if re.search(r"\bintended\b", text):
        return "intended"
    if re.search(r"budget|\bgoal\b|target|reduction from", text) and "accounting" not in text:
        return "budget-or-target"
    if re.search(r"^(measured|actual)$|\(measured\)$", text):
        return "measured"
    return "unstated"


def load() -> tuple[commission.Report, str, list[figures.Series], list[str]]:
    report, book, retrieved_at = commission.monitoring_workbook()
    year = int(re.match(r"\d{4}", report.title)[0])
    if not report.published:
        report.notes.append("Publication date missing. Check dates against the report before treating values as measurements.")
    series, skipped = [], []
    for name in book.names:
        if re.match(r"chapter 2$|techannex", plain(name)):
            found, left_out = figures.read(name, book.rows(name), year)
            series += found
            skipped += left_out
    if len(series) < 30:
        raise SourceError(f"only {len(series)} data series were recognised in the workbook, where over 200 are expected")
    return report, retrieved_at, series, skipped


def is_share(series: figures.Series) -> bool:
    """Percentages are stored as fractions: 0.08 for 8%."""
    return bool(series.unit and re.search(r"%|proportion", series.unit) and series.points and max(map(abs, series.points.values())) <= 1)


def describe(series: figures.Series) -> dict:
    periods = list(series.points)
    return {"figure": series.figure, "figure_title": series.title, "indicator": series.indicator, "series": series.label, "kind": kind(series.label),
            "unit": series.unit, "stored_as_fraction": is_share(series), "first_period": periods[0], "last_period": periods[-1], "sheet": series.sheet, "row": series.row}


def text_of(series: figures.Series) -> str:
    return plain(f"{series.figure} {series.title} {series.indicator or ''} {series.label} {series.unit or ''}")


def matching(args, series, skipped) -> tuple[list[figures.Series], list[str]]:
    words = plain(args.search or "").split()
    figure = None
    if args.figure:
        figure = plain(args.figure).removeprefix("figure ").strip()
        if figure not in {s.figure.removeprefix("Figure ") for s in series}:
            listed = sorted({s.figure.removeprefix("Figure ") for s in series}, key=lambda name: [int(part) for part in name.split(".")])
            raise InputError(f"unknown figure {args.figure!r}. Figures with data series: {', '.join(listed)}")
    chosen = [s for s in series if s.points and all(word in text_of(s) for word in words) and (figure is None or s.figure == f"Figure {figure}")
              and (not args.kind or kind(s.label) == args.kind)]
    left_out = [note for note in skipped if all(word in plain(note) for word in words) and (figure is None or f"(Figure {figure}," in note)]
    return chosen, left_out


def disagreements(chosen: list[figures.Series]) -> list[str]:
    """The report sometimes gives two values for what looks like the same thing."""
    notes, seen = [], {}
    for series in chosen:
        if series.indicator or kind(series.label) != "measured":
            continue
        earlier = seen.setdefault((plain(series.label), series.unit), series)
        shared = [p for p in series.points if p in earlier.points and abs(series.points[p] - earlier.points[p]) > 0.005 * abs(earlier.points[p])]
        if shared:
            year = max(shared)
            notes.append(f"{earlier.figure} and {series.figure} give different values for {series.label!r}: {earlier.points[year]} and {series.points[year]} in {year}. Say which figure you quote.")
    return notes


def budgets(args) -> Answer:
    report, retrieved_at, series, _ = load()
    wanted = {"emissions_budget": r"^emissions budgets \(annual average\)$", "recommended_by_commission": r"^recommended emissions budgets \(annual average\)$"}
    rows = {}
    for name, label in wanted.items():
        found = [s for s in series if re.search(r"first, second and third emissions budget", plain(s.title)) and re.search(label, plain(s.label))]
        if len(found) == 1:
            rows[name] = found[0]
    if "emissions_budget" not in rows:
        raise SourceError("the emissions budget row was not found")
    levels = rows["emissions_budget"].points
    if not rows["emissions_budget"].unit or not {str(y) for y in range(2022, 2036)} <= levels.keys():
        raise SourceError("incomplete annual budget levels for the first three periods")
    if "recommended_by_commission" in rows and levels.keys() != rows["recommended_by_commission"].points.keys():
        raise SourceError("budget and recommendation years do not agree")
    results = []
    for year, level in levels.items():
        advised = rows["recommended_by_commission"].points.get(year) if "recommended_by_commission" in rows else None
        last = results[-1] if results else None
        if last and (last["emissions_budget"], last["recommended_by_commission"]) == (level, advised) and int(year) == last["to_year"] + 1:
            last["to_year"] = int(year)
        else:
            results.append({"from_year": int(year), "to_year": int(year), "emissions_budget": level, "recommended_by_commission": advised,
                            "unit": f"{rows['emissions_budget'].unit} a year, averaged over the period", "figure": rows["emissions_budget"].figure})
    missing = [] if len(rows) == 2 else ["recommended_by_commission: row not found"]
    return Answer(report.workbook, results, retrieved_at=retrieved_at, latest_data=report.published, skipped=missing, warnings=[*report.notes, "Budgets limit net emissions. These are yearly averages, not period totals."],
                  latest_data_meaning="date the report was published", **report.about())


def listing(args) -> Answer:
    report, retrieved_at, series, skipped = load()
    chosen, left_out = matching(args, series, skipped)
    return Answer(report.workbook, [describe(s) for s in chosen], retrieved_at=retrieved_at, latest_data=newest(chosen, report.published), warnings=report.notes, skipped=left_out,
                  latest_data_meaning=NEWEST, **report.about())


def newest(chosen: list[figures.Series], published: str | None) -> str | None:
    """The last period before the report came out, in series that are not projections, plans or targets."""
    if not published:
        return None
    for kinds in (("measured", "provisional"), ("unstated",)):
        periods = [p for s in chosen if kind(s.label) in kinds for p in s.points if p < published[: len(p)]]
        if periods:
            return max(periods)
    return None


def later_than_report(series: figures.Series, published: str | None) -> bool:
    return published is not None and kind(series.label) == "unstated" and any(p > published[: len(p)] for p in series.points)


def values(args) -> Answer:
    if not args.search and not args.figure:
        raise InputError("give words to search for, or --figure. `list` shows what there is")
    if args.since and args.until and args.since > (args.until + "-12" if len(args.until) == 4 else args.until):
        raise InputError("--from is after --to")
    report, retrieved_at, series, skipped = load()
    chosen, left_out = matching(args, series, skipped)
    results, warnings = [], [*report.notes, *disagreements(chosen)]
    if not chosen and left_out:
        warnings.append("Matching series could not be read reliably. See skipped rows.")
    for item in chosen:
        points = {p: v for p, v in item.points.items() if (not args.since or p >= args.since[: len(p)]) and (not args.until or p <= args.until[: len(p)])}
        if not points:
            continue
        results.append({**describe(item), "values": points, "provisional_periods": sorted(item.provisional & set(points)), "notes": item.notes})
        if re.search(r"per metered connection \(gwh\)", plain(item.indicator)):
            warnings.append(f"{item.indicator}: the source prints GWh, but amounts this size for one connection fit kWh.")
        if later_than_report(item, report.published):
            warnings.append(f"{item.figure} {item.label!r} has values dated after the report was published ({report.published}). Do not quote those as measurements.")
    if chosen and not results:
        warnings.append(f"{len(chosen)} series match, but none has values in those years.")
    if not chosen and not left_out:
        warnings.append("No series matches. Try fewer words, or `list`.")
    if any(row["kind"] == "projected" for row in results):
        warnings.append("Projected series are scenarios or Government projections, not measurements.")
    return Answer(report.workbook, results, retrieved_at=retrieved_at, latest_data=newest(chosen, report.published), warnings=warnings, skipped=left_out,
                  latest_data_meaning=NEWEST, **report.about())


def quarter_table(book: Workbook) -> tuple[str, list[dict], list[str]]:
    """Stats NZ's quarterly emissions by sector and gas: (unit, one record for each sector and gas)."""
    for name in book.names:
        rows = book.rows(name)
        start = next((n for n in sorted(rows) if tidy(rows[n].get("A", "")) == "Sector" and tidy(rows[n].get("B", "")) == "Gas type"), None)
        title = " ".join(tidy(rows[n].get("A", "")) for n in rows if n < (start or 0))
        if start is None or "emissions by sector and gas" not in plain(title):
            continue
        header, unit = {}, tidy(rows.get(start + 2, {}).get("C", ""))
        for column, value in rows.get(start + 1, {}).items():
            day = as_date(value)
            text = re.fullmatch(r"(Mar|Jun|Sep|Dec)-(\d\d)( P)?", tidy(value)) if isinstance(value, str) else None
            if day and day.month in (3, 6, 9, 12):
                header[column] = (day.isoformat()[:7], False)
            elif text:
                header[column] = (f"20{text[2]}-{ {'Mar': '03', 'Jun': '06', 'Sep': '09', 'Dec': '12'}[text[1]] }", bool(text[3]))
            elif column_number(column) > 2:
                raise SourceError(f"quarter heading {value!r} is not understood")
        quarters = [quarter for quarter, _ in header.values()]
        if not quarters or quarters != sorted(set(quarters)) or not re.search(r"kilotonnes of carbon dioxide equivalents", plain(unit)):
            raise SourceError("the quarterly table's headings or unit have changed")
        records, sector = [], None
        for row in range(start + 3, max(rows) + 1):
            cells = rows.get(row, {})
            if any(column_number(c) > 2 and c not in header for c in cells):
                raise SourceError(f"unlabelled quarter in row {row}")
            if "B" not in cells:
                if set(cells) & header.keys() or any("B" in r for n, r in rows.items() if n > row):
                    raise SourceError(f"missing gas label at row {row}")
                if records:
                    break
                continue
            if ("A" in cells) != (tidy(cells["B"]) == "Carbon dioxide equivalents"):
                raise SourceError(f"sector heading and gas label disagree in row {row}")
            sector = tidy(cells["A"]) if "A" in cells else sector
            if not sector:
                raise SourceError(f"missing sector in row {row}")
            records.append({"sector": sector, "gas": tidy(cells["B"]), "row": row,
                            "values": {header[c][0]: number(v) for c, v in cells.items() if c in header and isinstance(v, float)},
                            "provisional_periods": [quarter for quarter, provisional in header.values() if provisional]})
        if records:
            return unit, records, quarters
    raise SourceError("the workbook does not have the table of quarterly emissions by sector and gas")


def quarterly(args) -> Answer:
    if args.last < 1:
        raise InputError("--last must be at least 1")
    for report in commission.reports(commission.MONITORING, r"^(\d{4}) monitoring report: emissions reduction", r"quarterly greenhouse gas emissions by sector"):
        break
    else:
        raise SourceError("none of the newest three reports links to the quarterly emissions workbook")
    body, retrieved_at = fetch(report.workbook, {commission.HOST}, 5_000_000)
    unit, records, quarters = quarter_table(Workbook(body))
    sectors, gases = list(dict.fromkeys(r["sector"] for r in records)), list(dict.fromkeys(r["gas"] for r in records))
    chosen = records
    if args.sector:
        chosen = [r for r in chosen if plain(args.sector) in plain(r["sector"])]
        if not chosen:
            raise InputError(f"unknown sector {args.sector!r}. Published: {', '.join(sectors)}")
    if args.gas != "all":
        chosen = [r for r in chosen if plain(args.gas) == plain(r["gas"])]
        if not chosen and plain(args.gas) not in map(plain, gases):
            raise InputError(f"unknown gas {args.gas!r}. Use all, or one of: {', '.join(gases)}")
    skipped = [f"row {r['row']} ({r['sector']}, {r['gas']}): no numbers" for r in chosen if not r["values"]]
    results = []
    for record in chosen:
        if record["values"]:
            window = quarters[-args.last:]
            kept = {p: record["values"][p] for p in window if p in record["values"]}
            missing = [p for p in window if p not in kept]
            if missing:
                skipped.append(f"row {record['row']} ({record['sector']}, {record['gas']}): missing {', '.join(missing)}")
            if not kept:
                continue
            results.append({**record, "values": kept, "provisional_periods": [p for p in record["provisional_periods"] if p in kept], "unit": "kt CO2e"})
    newest_quarter = max((max(r["values"]) for r in records if r["values"]), default=None)
    warnings = [*report.notes, "Each quarter is named by its last month. Stats NZ says these are estimates, not the official greenhouse gas inventory, and leaves out forestry and land use.",
                "Not seasonally adjusted: compare a quarter with the same quarter a year earlier."]
    if newest_quarter and (date.today() - date.fromisoformat(newest_quarter + "-28")).days > 270:
        warnings.append("Stats NZ has probably published later quarters than this copy.")
    return Answer(report.workbook, results, retrieved_at=retrieved_at, latest_data=newest_quarter, warnings=warnings, skipped=skipped, source_unit=unit, **STATS, **report.about())


def period(value: str) -> str:
    if not re.fullmatch(r"(19|20)\d\d(-(0[1-9]|1[0-2]))?", value):
        raise argparse.ArgumentTypeError("use a year such as 2024, or a month such as 2024-06")
    return value


def build() -> Parser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("budgets", help="emissions budgets set by the Government and those the Commission recommended")
    one.set_defaults(handler=budgets)
    two = commands.add_parser("list", help="which figures, indicators and series there are")
    two.set_defaults(handler=listing)
    three = commands.add_parser("series", help="the values of the series that match")
    three.add_argument("--from", dest="since", type=period, metavar="YEAR or YYYY-MM")
    three.add_argument("--to", dest="until", type=period, metavar="YEAR or YYYY-MM")
    three.set_defaults(handler=values)
    for command in (two, three):
        command.add_argument("search", nargs="?", help="words that must all appear in the figure title, indicator, series name or unit")
        command.add_argument("--figure", help="a figure number, such as 2.7 or 18")
        command.add_argument("--kind", choices=KINDS, help="only series whose label says this")
    four = commands.add_parser("quarterly", help="Stats NZ quarterly emissions by sector and gas")
    four.add_argument("--sector", help="part of a sector name, such as energy or agriculture")
    four.add_argument("--gas", default="Carbon dioxide equivalents", help="a gas, such as methane, or all (default: the total for all gases)")
    four.add_argument("--last", type=int, default=8, help="how many of the newest quarters (default 8)")
    four.set_defaults(handler=quarterly)
    for command in (one, two, three, four):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return parser


def show(row: dict) -> str:
    if "emissions_budget" in row:
        advised = row["recommended_by_commission"]
        return f"{row['from_year']}-{row['to_year']}: budget {row['emissions_budget']} | Commission recommended {advised if advised is not None else 'not found'} ({row['unit']})"
    if "gas" in row:
        return f"{row['sector']} | {row['gas']} ({row['unit']}): " + ", ".join(f"{p}{' P' if p in row['provisional_periods'] else ''} {v:,}" for p, v in row["values"].items())
    name = f"{row['figure']} | {row['indicator'] or row['figure_title']} | {row['series']} [{row['kind']}]"
    if "values" not in row:
        return f"{name} {row['unit'] or 'unit not stated'}, {row['first_period']} to {row['last_period']}"
    shown = {p: f"{v * 100:.4g}%" if row["stored_as_fraction"] else f"{v:,.6g}" for p, v in row["values"].items()}
    return f"{name}\n    {row['unit'] or 'unit not stated'}: " + ", ".join(f"{p}{' (provisional)' if p in row['provisional_periods'] else ''} {v}" for p, v in shown.items())


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, publisher=PUBLISHER, licence=LICENCE, source_url=commission.MONITORING, show=show)


if __name__ == "__main__":
    raise SystemExit(main())
