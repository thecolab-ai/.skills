#!/usr/bin/env python3
"""Passenger scores, equipment interruptions and average charges at New Zealand's three regulated airports."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import support
from support import ArgumentParser, SkillError, changed, number, one_of, positive, run, some_of, tidy, year
from workbook import Workbook

PAGE = ("https://www.comcom.govt.nz/regulated-industries/airports/regulated-airports-performance-and-data/"
        "information-disclosed-by-airports/")
NAME = "nz-airport-service-disclosures"
COLUMNS = ("Airport", "Disclosure year", "Actual or forecast", "Section", "Category", "Sub-category", "Description", "Period beginning", "Period ending", "Units", "Value")
QUARTERS = {"Annual average": "annual_average", "Quarter 1": "quarter_1", "Quarter 2": "quarter_2", "Quarter 3": "quarter_3", "Quarter 4": "quarter_4"}
YEAR_NOTE = "Auckland and Christchurch report years to 30 June, Wellington to 31 March."
POWER = "The percentage of time that FEGP is unavailable due to interruptions"


def as_date(raw: str | None) -> date | None:
    """A workbook date: days since 1899-12-30."""
    days = number(raw)
    return date(1899, 12, 30) + timedelta(days=int(days)) if days is not None and 30000 < days < 80000 else None


def load(section: str, skipped: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Actual figures of one schedule, each with its airport and year."""
    page_html = support.fetch_page(PAGE, "airports")
    urls = support.links(page_html, PAGE, r"(?i)/regulated-airports-information-disclosure-database[^/]*\.xlsx$")
    if len(urls) != 1:
        raise changed(f"expected one airports database on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    book = Workbook(body, "the airports database")
    release = next((" ".join(text.split()) for _, cells in book.rows("Cover") for text in cells.values() if text.strip().startswith("Version")), None)
    rows = []
    for raw in book.table("Database", COLUMNS):
        if not (raw["Section"] or "").startswith(section) or raw["Actual or forecast"] != "Actual":
            continue
        label = f"row {raw['_row']} ({raw['Airport']} {raw['Disclosure year']} {raw['Category']} {raw['Description']})"
        when, start, end = number(raw["Disclosure year"]), as_date(raw["Period beginning"]), as_date(raw["Period ending"])
        value = number(raw["Value"])
        if (not raw["Airport"] or not start or not end or start > end or when != end.year
                or (value is None and raw["Value"]) or (value is not None and value < 0)):
            skipped.append(label)
            continue
        rows.append({"airport": raw["Airport"].removesuffix(" Airport"), "disclosure_year": int(when), "period_start": start.isoformat(), "period_end": end.isoformat(),
                     "category": raw["Category"] or "", "sub": raw["Sub-category"] or "", "description": raw["Description"] or "", "units": raw["Units"] or "",
                     "value": None if value is None else tidy(round(value, 4)), "label": label})
    if not rows:
        raise changed(f"the airports database has no actual figures for schedule {section}")
    return rows, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "file_release": release}


HEAD = ("airport", "disclosure_year", "period_start", "period_end")


def put(table: dict[tuple, dict[str, Any]], row: dict[str, Any], names: dict[str, Any], fields: tuple[str, ...], field: str, value: Any) -> None:
    """Set one field of the record that these names identify. Two different figures for it mean the file changed."""
    head = {**{name: row[name] for name in HEAD}, **names}
    entry = table.setdefault(tuple(head.values()), {**head, **{name: None for name in fields}})
    if entry[field] is not None and value is not None and entry[field] != value:
        raise changed(f"the source has two different figures for {row['label']}")
    entry[field] = value if value is not None else entry[field]


def pick(records: list[dict[str, Any]], args: Any) -> list[dict[str, Any]]:
    if not records:
        raise changed("none of the expected measures is in the airports database")
    if args.airport:
        airport = one_of(re.sub(r"(?i)\s+airport$", "", args.airport.strip()), {r["airport"] for r in records}, "airport in this source")
        records = [r for r in records if r["airport"] == airport]
    first, last = min(r["disclosure_year"] for r in records), max(r["disclosure_year"] for r in records)
    if args.year and args.all_years:
        raise SkillError(2, "use --year or --all-years, not both")
    if args.year and not first <= args.year <= last:
        raise SkillError(2, f"the years published here run from {first} to {last}")
    if not args.all_years:
        newest = {a: max(r["disclosure_year"] for r in records if r["airport"] == a) for a in {r["airport"] for r in records}}
        records = [r for r in records if r["disclosure_year"] == (args.year or newest[r["airport"]])]
    return records


def answer(records: list[dict[str, Any]], everything: list[dict[str, Any]], extra: dict[str, Any], args: Any, skipped: list[str], columns: tuple[str, ...],
           note: str, warnings: list[str] | None = None) -> support.Answer:
    warnings = warnings or []
    newest: dict[str, str] = {}
    for record in everything:
        newest[record["airport"]] = max(record["period_end"], newest.get(record["airport"], ""))
    airports = {r["airport"] for r in records} or set(newest)
    old = [f"{a} ({newest[a]})" for a in sorted(airports) if (support.today() - date.fromisoformat(newest[a])).days > 850]
    if old:
        warnings.append(f"STALE: the newest year ended more than two years ago for {', '.join(old)}.")
    records.sort(key=lambda r: (r["airport"], -r["disclosure_year"]))  # the source's own order within a year
    shown, counts = support.page(records, args.limit)
    extra.update(latest_data=max(newest[a] for a in airports), **counts, newest_year_end_by_airport=dict(sorted(newest.items())), note=f"{note} {YEAR_NOTE}")
    return shown, support.finish(extra, warnings, skipped), columns


def cmd_satisfaction(args):
    skipped: list[str] = []
    rows, extra = load("14:", skipped)
    table: dict[tuple, dict[str, Any]] = {}
    unscored: set[tuple] = set()
    for row in rows:
        field = QUARTERS.get(row["sub"])
        terminal = row["category"].removesuffix(" terminal").casefold()
        value = row["value"]
        if not field or terminal not in ("domestic", "international") or row["units"] != "score out of 5" or (value and not 1 <= value <= 5):
            skipped.append(row["label"])
            continue
        if value == 0:  # the scale starts at 1; airports wrote 0 when there was no survey
            unscored.add((row["airport"], row["disclosure_year"], terminal, row["description"]))
            value = None
        put(table, row, {"terminal": terminal, "question": row["description"]}, tuple(QUARTERS.values()), field, value)
    everything = list(table.values())
    records = pick(everything, args)
    if args.terminal:
        records = [r for r in records if r["terminal"] == args.terminal]
    if args.question:
        questions = some_of(args.question, {r["question"] for r in everything}, "survey question", every=True)
        records = [r for r in records if r["question"] in questions]
    full = [r for r in records if any(r[name] is not None for name in QUARTERS.values())]
    warnings = []
    for r in full:
        quarters = [r[f"quarter_{n}"] for n in range(1, 5) if r[f"quarter_{n}"] is not None]
        if (r["airport"], r["disclosure_year"], r["terminal"], r["question"]) in unscored and quarters and r["annual_average"] is not None and r["annual_average"] < min(quarters) - 0.01:
            warnings.append(f"DOUBTFUL: the published annual average {r['annual_average']} for {r['airport']} {r['disclosure_year']} {r['terminal']} '{r['question']}' counts a quarter without a survey as 0.")
    if records and not full:
        warnings.append(f"The source lists {len(records)} question(s) for this choice but gives no scores: there was no survey, or none was reported.")
    extra.update(units="score out of 5 (1 poor, 3 good, 5 excellent)", questions_without_scores=len(records) - len(full))
    note = ("Scores come from each airport's passenger survey. A waiting-time score is how satisfied people were, not minutes. Quarters are those of the reporting year, "
            "so quarter 1 starts on period_start. A blank quarter has no readable score, as during the 2020 to 2022 border closure; questions with no score at all are left out and counted.")
    return answer(full, everything, extra, args, skipped, ("airport", "disclosure_year", "terminal", "question", *QUARTERS.values()), note, warnings)


def cmd_interruptions(args):
    skipped: list[str] = []
    rows, extra = load("11:", skipped)
    fields = ("interruptions", "hours", "percent_of_time_unavailable")
    table: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        names = {"service": row["category"], "cause": row["sub"].casefold()}
        value = row["value"]
        if row["description"] == "Number of interruptions" and row["units"] == "number":
            put(table, row, names, fields, "interruptions", value)
        elif row["description"] == "Hours interrupted" and row["units"] == "hours":
            put(table, row, names, fields, "hours", value)
        elif row["description"] == POWER and row["units"] == "proportion" and (value or 0) <= 1:
            put(table, row, {**names, "cause": "total"}, fields, "percent_of_time_unavailable", None if value is None else tidy(round(100 * value, 2)))
        else:
            skipped.append(row["label"])
    everything = list(table.values())
    if not {"interruptions", "hours"} <= {name for r in everything for name in fields if r[name] is not None}:
        raise changed("schedule 11 no longer has the number and hours of interruptions")
    records = pick(everything, args)
    if args.service:
        services = some_of(args.service, {r["service"] for r in everything}, "airport service", every=True)
        records = [r for r in records if r["service"] in services]
    if not args.causes:
        records = [r for r in records if r["cause"] == "total"]
    extra["units"] = "interruptions: number in the year; hours: total hours in the year"
    note = ("Cause is who was responsible: the airport, airlines or others, or undetermined; total is all three. Hours are blank in some totals where the number of interruptions is 0. "
            "An interruption is 15 minutes or longer without a service a scheduled flight needed; planned closures and runway closures for weather are not counted. "
            "'On-time departure delay' counts scheduled flights held up more than 15 minutes mainly by such interruptions. It is not the punctuality of all flights.")
    return answer(records, everything, extra, args, skipped, ("airport", "disclosure_year", "service", "cause", "interruptions", "hours", "percent_of_time_unavailable"), note)


def cmd_charges(args):
    skipped: list[str] = []
    rows, extra = load("17b:", skipped)
    table: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        unit = {"$ / passenger": "NZD per passenger", "$ / tonne": "NZD per tonne of maximum take-off weight"}.get(row["units"])
        if not unit:
            skipped.append(row["label"])
            continue
        put(table, row, {"charge": row["description"], "basis": row["sub"], "unit": unit}, ("value",), "value", row["value"])
    everything = list(table.values())
    records = pick(everything, args)
    if args.per:
        records = [r for r in records if r["unit"].startswith(f"NZD per {args.per}")]
    note = ("Averages of what the airport received for regulated services, mostly paid by airlines: airfield (runways, taxiways, aprons) and specified passenger terminal activities. "
            "They are not a fee on a ticket and leave out parking, shops, and security and border levies. The combined rows include the separate ones, so do not add rows.")
    return answer(records, everything, extra, args, skipped, ("airport", "disclosure_year", "charge", "basis", "value", "unit"), note)


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, summary: str) -> Any:
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--airport", help="Auckland, Christchurch or Wellington")
        command.add_argument("--year", type=year, help="disclosure year (default: each airport's newest)")
        command.add_argument("--all-years", action="store_true", help="every published year")
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        return command

    satisfaction = add("satisfaction", cmd_satisfaction, "passenger survey scores out of 5")
    satisfaction.add_argument("--terminal", choices=("domestic", "international"))
    satisfaction.add_argument("--question", help="words in the survey question, such as security or washrooms")
    interruptions = add("interruptions", cmd_interruptions, "interruptions to runways, airbridges, baggage systems and departures")
    interruptions.add_argument("--service", help="words in the service, such as runway, airbridges or baggage")
    interruptions.add_argument("--causes", action="store_true", help="split by who was responsible")
    charges = add("charges", cmd_charges, "average regulated charge per passenger or tonne")
    charges.add_argument("--per", choices=("passenger", "tonne"))
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
