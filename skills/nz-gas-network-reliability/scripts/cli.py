#!/usr/bin/env python3
"""Interruptions, leaks and emergency response of New Zealand's gas pipeline businesses, from Commerce Commission disclosures."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

import support
from disclosures import given, stream
from support import ArgumentParser, SkillError, changed, choices, fold, number, one_of, positive, run, some_of, tidy, year

PAGE = ("https://www.comcom.govt.nz/regulated-industries/gas-pipelines/gas-pipelines-performance-and-data/"
        "information-disclosed-by-gas-pipeline-businesses/")
NAME = "nz-gas-network-reliability"
COLUMNS = ("NETWORK", "DISC_YR", "SECTION", "CATEGORY", "SUB_CATEGORY", "DESCRIPTION", "PERIOD_BEGINNING", "PERIOD_ENDING", "UNITS", "VALUE")
YEAR_NOTE = "Powerco and Firstgas report years to 30 September, Vector and GasNet to 30 June."
HEAD = ("company", "disclosure_year", "period_start", "period_end")
CLASSES = {"Class A": "planned_by_transmission", "Class B": "planned_on_network", "Class C": "unplanned_on_network",
           "Class D": "unplanned_by_transmission", "Class I": "unplanned_third_party_damage", "Total": "total"}
EMERGENCY = {"Number of emergencies": ("emergencies", 1), "Average call response time": ("average_response_hours", 1),
             "Proportion of emergencies responded to within 1 hour": ("within_1_hour_percent", 100),
             "Proportion of emergencies responded to within 3 hours": ("within_3_hours_percent", 100)}
CONDITION = {"Gas escapes": "public_reported_gas_escapes_per_1000_km", "Leaks detected": "leaks_found_by_survey_per_1000_km",
             "Third party damage": "third_party_damage_per_1000_km", "Poor pressure": "poor_pressure_events"}


def load(kind: str, sections: tuple[str, ...], skipped: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Whole-company rows of the distribution (GDB) or transmission (GTB) file. Part networks would count things twice."""
    page_html = support.fetch_page(PAGE, "_ID_Full_")
    urls = support.links(page_html, PAGE, rf"/{kind}_ID_Full_[^/]*csv\.gz$")
    if len(urls) != 1:
        raise changed(f"expected one {kind} disclosure file on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    rows = []
    for raw in stream(body, f"the {kind} file", (kind, *COLUMNS), skipped):
        if not raw["SECTION"].startswith(sections) or (kind == "GDB" and raw["NETWORK"] != "All"):
            continue
        label = f"{raw[kind]} {raw['DISC_YR']} {raw['DESCRIPTION'][:60]} {raw['SUB_CATEGORY'][:30]}".strip()
        text, value, when = given(raw["VALUE"]), number(raw["VALUE"]), number(raw["DISC_YR"])
        try:
            start, end = (date.fromisoformat(raw[key]) if given(raw[key]) else None for key in ("PERIOD_BEGINNING", "PERIOD_ENDING"))
        except ValueError:
            skipped.append(label)
            continue
        if (when is None or not when.is_integer() or not 1900 <= when <= support.today().year
                or (end and (end.year != when or (start and start > end))) or (text is not None and (value is None or value < 0))):
            skipped.append(label)
            continue
        rows.append({"company": raw[kind], "network": raw["NETWORK"], "disclosure_year": int(when), "period_start": given(raw["PERIOD_BEGINNING"]),
                     "period_end": given(raw["PERIOD_ENDING"]), "section": raw["SECTION"], "category": raw["CATEGORY"].strip().rstrip(":"), "sub": raw["SUB_CATEGORY"].strip(),
                     "description": " ".join(raw["DESCRIPTION"].split()), "units": raw["UNITS"], "value": tidy(value), "label": label})
    if not rows:
        raise changed(f"the {kind} file has no rows for schedule {' or '.join(sections)}")
    release = re.search(r"_(20\d\d\.\d+\.v\d+)\.", urls[0])
    return rows, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "file_release": release.group(1) if release else None}


def put(table: dict[tuple, dict[str, Any]], row: dict[str, Any], names: dict[str, Any], fields: tuple[str, ...], field: str, value: Any) -> None:
    """Set one field of the record that these names identify. Two different figures for it mean the file changed."""
    head = {**{name: row[name] for name in HEAD}, **names}
    entry = table.setdefault(tuple(fold(str(part)) for part in head.values()), {**head, **{name: None for name in fields}})
    if entry[field] is not None and value is not None and entry[field] != value:
        raise changed(f"the source has two different figures for {row['label']}")
    entry[field] = value if value is not None else entry[field]


def answer(everything: list[dict[str, Any]], fields: tuple[str, ...], extra: dict[str, Any], args: Any, skipped: list[str], note: str) -> support.Answer:
    if not everything:
        raise changed("the source no longer has this table under the name this skill knows")
    seen = {name for r in everything for name in fields if r[name] is not None}
    if missing := set(fields) - seen:
        raise changed(f"the source no longer has figures for: {', '.join(sorted(missing))}")
    records, warnings = everything, []
    if args.company:
        company = one_of(re.sub(r"(?i)^first\s*gas\b", "First Gas", args.company.strip()), {r["company"] for r in records}, "gas network company")
        records = [r for r in records if r["company"] == company]
    company_records = records
    first, last = min(r["disclosure_year"] for r in records), max(r["disclosure_year"] for r in records)
    if args.year and args.all_years:
        raise SkillError(2, "use --year or --all-years, not both")
    if args.year and not first <= args.year <= last:
        raise SkillError(2, f"the years published here run from {first} to {last}")
    newest = {c: max((r["disclosure_year"], r["period_end"] or "") for r in records if r["company"] == c) for c in {r["company"] for r in records}}
    if args.command == "transmission":  # one network with successive owners
        newest = {c: max(newest.values()) for c in newest}
    if not args.all_years:
        records = [r for r in records if r["disclosure_year"] == (args.year or newest[r["company"]][0])]
    if getattr(args, "region", None):
        regions = some_of(args.region, {r["region"] for r in everything}, "region", every=True)
        used = {r["region"] for r in records}
        records = [r for r in records if r["region"] in regions]
        if not records and not any(r["region"] in regions for r in company_records):
            warnings.append(f"No records for {', '.join(regions)} under {company}. For this choice the source has: {choices(used)}.")
        elif not records:
            warnings.append(f"The region name {', '.join(regions)} is used in other years only. For this choice the source has: {choices(used)}.")
    companies = {r["company"] for r in records} or set(newest)
    old = [f"{c} ({newest[c][1] or newest[c][0]})" for c in sorted(companies) if (support.today() - date.fromisoformat(newest[c][1] or f"{newest[c][0]}-09-30")).days > 850]
    if old:
        warnings.append(f"STALE: the newest figures are more than two years old for {', '.join(old)}.")
    records.sort(key=lambda r: (r["company"], -r["disclosure_year"]))  # the source's own order within a year
    shown, counts = support.page(records, args.limit)
    ends = [newest[c][1] for c in companies if newest[c][1]]
    extra.update(latest_data=max(ends) if ends else str(max(newest[c][0] for c in companies)), **counts, note=f"{note} {YEAR_NOTE}")
    columns = ("company", "disclosure_year", *(("region",) if "region" in everything[0] else ()), *fields)
    return shown, support.finish(extra, warnings, skipped), columns


def region(name: str) -> str | None:
    """None where the disclosure form was left with its own placeholder."""
    return None if given(name) is None or re.match(r"Region_\d|Note:|0$", name) else name


def cmd_interruptions(args):
    skipped: list[str] = []
    rows, extra = load("GDB", ("10a(i)",), skipped)
    table: dict[tuple, dict[str, Any]] = {}
    fields = tuple(CLASSES.values())
    for row in rows:
        if row["category"] == "Interruptions by class":
            field = next((name for start, name in CLASSES.items() if row["description"].startswith(start)), None)
            if field:
                put(table, row, {}, fields, field, row["value"])
            else:
                skipped.append(row["label"])
    extra["units"] = "number of interruptions in the year"
    note = ("An interruption is a loss of gas supply above the customer's own valve, and may affect one customer. Planned ones include routine work with notice. "
            "'By transmission' means the cause was on the high-pressure network. Total includes all the classes.")
    return answer(list(table.values()), fields, extra, args, skipped, note)


def cmd_outages(args):
    skipped: list[str] = []
    rows, extra = load("GDB", ("10a(i)",), skipped)
    table: dict[tuple, dict[str, Any]] = {}
    names = {"Number of unplanned outage events": "unplanned_outage_events", "Number of unplanned outage events caused by third party damage": "of_which_third_party_damage"}
    for row in rows:
        where = region(row["description"])
        if row["category"] in names and where:
            put(table, row, {"region": where}, tuple(names.values()), names[row["category"]], row["value"])
    extra["units"] = "number of events in the year"
    return answer(list(table.values()), tuple(names.values()), extra, args, skipped,
                  "An outage event is an unplanned interruption that affects more than 5 customer connections, so there are far fewer than interruptions. Regions are each company's own.")


def cmd_emergencies(args):
    skipped: list[str] = []
    rows, extra = load("GDB", ("10b(ii)",), skipped)
    table: dict[tuple, dict[str, Any]] = {}
    fields = tuple(name for name, _ in EMERGENCY.values())
    for row in rows:
        where = region(row["sub"])
        if not row["category"].startswith("Response time") or not where:
            continue
        field, factor = next((pair for start, pair in EMERGENCY.items() if row["description"].startswith(start)), (None, 0))
        if (not field or (factor == 100 and (row["units"] != "proportion" or (row["value"] or 0) > 1))
                or (field == "average_response_hours" and row["units"] != "hours")):
            skipped.append(row["label"])
            continue
        put(table, row, {"region": where}, fields, field, None if row["value"] is None else tidy(round(row["value"] * factor, 3)))
    for entry in table.values():
        if entry["emergencies"] == 0:  # the form then holds zeros for times and shares that do not exist
            entry.update({name: None for name in fields[1:]})
    extra["units"] = "average response in hours; shares in percent of the emergencies in the year"
    result = answer(list(table.values()), fields, extra, args, skipped,
                    "An emergency is a gas escape or fire that needs the emergency services, an unplanned outage to more than 5 connections, or an evacuation because of gas. "
                    "Some regions have only a few a year, so one slow response moves the share a lot. Regions are each company's own.")
    odd = [f"{r['company']} {r['disclosure_year']} {r['region']}" for r in result[0]
           if r["within_3_hours_percent"] is not None and r["within_3_hours_percent"] < (r["within_1_hour_percent"] or 0)]
    if odd:
        result[1].setdefault("warnings", []).append(f"DOUBTFUL: the source gives a smaller share within 3 hours than within 1 hour for {'; '.join(odd)}.")
    return result


def cmd_leaks(args):
    skipped: list[str] = []
    rows, extra = load("GDB", ("10b(i)",), skipped)
    table: dict[tuple, dict[str, Any]] = {}
    unclear = 0
    for row in rows:
        field, where = CONDITION.get(row["category"]), region(row["sub"])
        if not field or not where:
            continue
        value = row["value"]
        if "(events/km)" in row["description"]:  # early forms: some companies gave events per km, others per 1000 km
            value, unclear = None, unclear + 1
        put(table, row, {"region": where}, tuple(CONDITION.values()), field, None if value is None else tidy(round(value, 3)))
    extra["units"] = "events per 1,000 km of pipe in the year; poor pressure events are a number"
    result = answer(list(table.values()), tuple(CONDITION.values()), extra, args, skipped,
                    "Public reported gas escapes are confirmed escapes that people reported, without digging damage and leaks found by survey. Rates allow for network length, so a short network can have "
                    "a high rate from few leaks. Regions are each company's own.")
    if unclear and any(r["disclosure_year"] <= 2014 for r in result[0]):
        result[1].setdefault("warnings", []).append("Third-party damage in 2013 and 2014 is left blank where the source's unit is unclear (events per km or per 1,000 km).")
    return result


def cmd_service(args):
    skipped: list[str] = []
    rows, extra = load("GDB", ("10b(i)", "10b(ii)"), skipped)
    table: dict[tuple, dict[str, Any]] = {}
    fields = ("emergency_calls_answered_in_30_seconds_percent", "failed_odour_tests", "complaints_per_1000_customers")
    for row in rows:
        value = row["value"]
        if row["category"] == "Telephone calls":
            if value is not None and value > 1:
                skipped.append(row["label"])
            else:
                put(table, row, {}, fields, fields[0], None if value is None else tidy(round(100 * value, 2)))
        elif row["description"] == "Number of non-compliant odour tests":
            put(table, row, {}, fields, fields[1], value)
        elif row["category"].startswith("Number of complaints"):
            put(table, row, {}, fields, fields[2], None if value is None else tidy(round(1000 * value, 4)))
    return answer(list(table.values()), fields, extra, args, skipped,
                  "Failed odour tests are checks where the gas did not smell as strongly as the standard requires. Complaints are published per customer and shown here per 1,000.")


def cmd_transmission(args):
    skipped: list[str] = []
    rows, extra = load("GTB", ("10a(i)", "10b"), skipped)
    records = []
    for row in rows:
        listed = row["category"] == "Unplanned interruptions in transmission systems"
        if listed and row["value"] is None:
            continue  # the form says there were none
        measure = "event listed by the company" if listed else row["description"] if row["description"] == row["category"] else f"{row['category']}: {row['description']}"
        value = row["value"]
        unit = {"No.": "number", "proportion": "percent", "Hours": "hours"}.get(row["units"], row["units"])
        if "1000 km" in measure:
            unit = "per 1,000 km of pipe"
        if unit == "percent" and value is not None:
            if value > 1:
                skipped.append(row["label"])
                continue
            value = tidy(round(100 * value, 2))
        records.append({**{name: row[name] for name in HEAD}, "network": row["network"], "measure": measure, "event": row["description"] if listed else None, "value": value, "unit": unit})
    result = answer(records, ("value",), extra, args, skipped,
                    "The transmission network is the high-pressure pipelines that feed towns, power stations and large factories. 'Curtailment' is an instruction to use less gas. "
                    "Before 2018 the pipelines had two owners, listed separately.")
    return result[0], result[1], ("company", "disclosure_year", "measure", "event", "value", "unit")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, func, summary, regional in (
            ("interruptions", cmd_interruptions, "planned and unplanned supply interruptions by company", False),
            ("outages", cmd_outages, "unplanned outages to more than 5 customers, by region", True),
            ("emergencies", cmd_emergencies, "number of emergencies and response times, by region", True),
            ("leaks", cmd_leaks, "gas escapes, survey leaks, digging damage and poor pressure, by region", True),
            ("service", cmd_service, "emergency calls answered, odour tests and complaints by company", False),
            ("transmission", cmd_transmission, "the high-pressure network: interruptions, leaks and incidents", False)):
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--company", help="Powerco, Vector, GasNet or Firstgas")
        if regional:
            command.add_argument("--region", help="region as the company names it, such as Taranaki or 'Hutt Valley'")
        command.add_argument("--year", type=year, help="disclosure year (default: each company's newest)")
        command.add_argument("--all-years", action="store_true", help="every published year")
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
