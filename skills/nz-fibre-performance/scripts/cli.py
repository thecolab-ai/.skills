#!/usr/bin/env python3
"""Fibre downtime, faults, connection times and premises passed by area, from Commerce Commission disclosures."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable

import support
from disclosures import given, stream
from support import ArgumentParser, SkillError, changed, month, number, one_of, positive, run, some_of, tidy

PAGE = ("https://www.comcom.govt.nz/regulated-industries/fibre/regulated-fibre-provider-performance-and-data/"
        "information-disclosed-by-fibre-providers/")
NAME = "nz-fibre-performance"
FILES = {"quality": r"/Fibre_ID_Quality_[^/]*csv\.gz$", "finance": r"/Fibre_ID_Finance_AM_[^/]*csv\.gz$"}
COLUMNS = ("COMPANY", "DISC_YR", "SECTION", "CATEGORY1", "CATEGORY2", "CATEGORY3", "DESCRIPTION", "VALUE", "UNITS", "TEXT_INPUT", "OBS_MONTH")
AREA_NOTE = "Areas are the ones each provider reports on and differ between providers. They cannot show whether one address was affected."
MINUTES = "minutes"
PERCENT = "percent"

# Published description -> (name in the answer, kind). A proportion is shown as a percentage.
DOWNTIME = {
    "Average downtime|Average unplanned downtime": ("average_unplanned_minutes_per_connection", MINUTES),
    "Average downtime|Average unplanned downtime excluding force majeure events": ("average_unplanned_minutes_excluding_force_majeure", MINUTES),
    "Average downtime|Unplanned downtime": ("unplanned_minutes_all_connections", MINUTES),
    "Average downtime|Planned downtime": ("planned_minutes_all_connections", MINUTES),
    "Average downtime|Average number of connections": ("average_connections", "count"),
    "Average number of connections": ("average_connections", "count"),
    "Notification of outages by layer|Percentage of notified planned outages": ("planned_outages_notified_percent", PERCENT),
    "Notification of outages by layer|Percentage of notified unplanned outages": ("unplanned_outages_notified_percent", PERCENT),
}
FAULTS = {
    "Number of faults": ("faults", "count"),
    "Faults per 100 connections": ("faults_per_100_connections", "count"),
    "Percentage of regulated provider faults that met expected restoration time": ("restored_within_expected_time_percent", PERCENT),
    "Percentage of regulated provider faults not restored within 2 calendar days": ("not_restored_within_2_days_percent", PERCENT),
}
PROVISIONING = {
    "Median Provisioning time|Days": ("median_days", "days"),
    "Total connections provisioned|Number": ("connections_provisioned", "count"),
    "Percentage met agreed date": ("met_agreed_date_percent", PERCENT),
    "Percentage of simple new connection orders that took ≥ 50 calendar days": ("took_50_days_or_more_percent", PERCENT),
    "Percentage of complex new connection orders that took ≥ 120 calendar days": ("took_120_days_or_more_percent", PERCENT),
}
LAYERS = {"1": "Layer 1", "2": "Layer 2", "ont": "ONT", "none": "No fault found"}
TOTAL = "All areas"


def load(kind: str, sections: tuple[str, ...], skipped: list[str]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    page_html = support.fetch_page(PAGE, "Fibre_ID_")
    urls = support.links(page_html, PAGE, FILES[kind])
    if len(urls) != 1:
        raise changed(f"expected one fibre {kind} file on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    rows = [row for row in stream(body, f"the fibre {kind} file", COLUMNS, skipped) if row["SECTION"].startswith(sections)]
    if not rows:
        raise changed(f"the fibre {kind} file has no rows for schedule {' or '.join(sections)}")
    release = re.search(r"_(20\d\d\.\d+\.\d+)[-.]", urls[0])
    return rows, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "file_release": release.group(1) if release else None}


def figure(row: dict[str, str], kind: str) -> tuple[float | int | None, bool]:
    """(value, readable). Some percentages were typed as text such as 100%; blanks and dashes mean none was given."""
    text = given(row["VALUE"])
    if text is None:
        typed = given(row["TEXT_INPUT"].replace("\xa0", " "))
        if typed is None or typed == "-":
            return None, True
        if kind == PERCENT and typed.endswith("%") and (share := number(typed[:-1])) is not None and 0 <= share <= 100:
            return tidy(share), True
        return None, False
    value = number(text)
    if value is None or value < 0:
        return None, False
    if kind == PERCENT:
        return (tidy(round(100 * value, 2)), True) if row["UNITS"] == "proportion" and value <= 1.0001 else (None, False)
    units = {MINUTES: ("minutes", "minutes per connection"), "days": ("days",), "count": ("No.",)}
    if row["UNITS"] not in units[kind]:
        return None, False
    return tidy(value), True


def monthly(rows: list[dict[str, str]], measures: dict[str, tuple[str, str]], names: dict[str, str], skipped: list[str]) -> list[dict[str, Any]]:
    """One record for each provider, area, month and category, with a field for every measure."""
    table: dict[tuple, dict[str, Any]] = {}
    known = 0
    for row in rows:
        if row["DESCRIPTION"] not in measures:
            continue
        known += 1
        field, kind = measures[row["DESCRIPTION"]]
        label = f"{row['COMPANY']} {row['CATEGORY1']} {row['OBS_MONTH']} {row['DESCRIPTION']}"
        try:
            when = date.fromisoformat(row["OBS_MONTH"]).isoformat()
        except ValueError:
            skipped.append(label)
            continue
        value, readable = figure(row, kind)
        if not readable:
            skipped.append(f"{label} ({(row['VALUE'], row['TEXT_INPUT'])})")
            continue
        head = {"provider": row["COMPANY"], "area": row["CATEGORY1"], "month": when[:7], **{name: row[column] for name, column in names.items()}}
        entry = table.setdefault(tuple(head.values()), {**head, **{name: None for name, _ in measures.values()}})
        if entry[field] is not None and value is not None and entry[field] != value:
            raise changed(f"the source has two different figures for {label}")
        entry[field] = value if value is not None else entry[field]
    if not known:
        raise changed("none of the expected measures is in the file")
    return list(table.values())


def pick(records: list[dict[str, Any]], args: Any) -> list[dict[str, Any]]:
    if args.provider:
        provider = one_of(args.provider, (r["provider"] for r in records), "fibre provider")
        records = [r for r in records if r["provider"] == provider]
    if args.area:
        areas = some_of(args.area, (r["area"] for r in records if r["area"] != TOTAL), "reporting area", every=True)
        records = [r for r in records if r["area"] in areas]
    return records


def period(records: list[dict[str, Any]], args: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """The months asked for, or each provider's newest --months."""
    if args.start and args.end and args.start > args.end:
        raise SkillError(2, f"--from {args.start} is after --to {args.end}")
    if not records:
        return [], []
    ends: dict[str, str] = {}
    for record in records:
        ends[record["provider"]] = max(record["month"], ends.get(record["provider"], ""))
    warnings = []
    if args.start or args.end:
        if args.months:
            raise SkillError(2, "use --months, or --from and --to, not both")
        first, last = min(r["month"] for r in records), max(ends.values())
        if (args.start and args.start > last) or (args.end and args.end < first):
            raise SkillError(2, f"the published months run from {first} to {last}")
        if args.start and args.start < first:
            warnings.append(f"INCOMPLETE: figures start in {first}.")
        for provider, end in sorted(ends.items()):
            if not args.end and args.start > end or args.end and args.end > end:
                warnings.append(f"INCOMPLETE: {provider} figures end in {end}.")
        records = [r for r in records if (not args.start or r["month"] >= args.start) and (not args.end or r["month"] <= args.end)]
    else:
        keep = {p: sorted({r["month"] for r in records if r["provider"] == p})[-(args.months or 12):] for p in ends}
        records = [r for r in records if r["month"] in keep[r["provider"]]]
    def index(month: str) -> int:
        return int(month[:4]) * 12 + int(month[5:])

    for provider, last in ends.items():
        months = {r["month"] for r in records if r["provider"] == provider}
        if not months:
            warnings.append(f"INCOMPLETE: {provider} has no figures in the requested period.")
            continue
        if args.start or args.end:
            expected = index(args.end or last) - index(args.start or min(months)) + 1
        else:
            expected = max(args.months or 12, index(last) - index(min(months)) + 1)
        if len(months) < expected:
            warnings.append(f"INCOMPLETE: {provider} has {len(months)} of {expected} months.")
    return records, warnings


def answer(records: list[dict[str, Any]], everything: list[dict[str, Any]], extra: dict[str, Any], args: Any, warnings: list[str],
           skipped: list[str], columns: tuple[str, ...], note: str) -> support.Answer:
    newest: dict[str, str] = {}
    for record in everything:
        newest[record["provider"]] = max(record["month"], newest.get(record["provider"], ""))
    records.sort(key=lambda r: (r["area"] == TOTAL, r["area"], r["provider"], [str(v) for k, v in r.items() if k in ("layer", "fault_location", "order_type")], r["month"]))
    shown, counts = support.page(records, args.limit)
    counts["complete"] = counts["complete"] and not warnings
    old = [f"{provider} ({end})" for provider, end in sorted(newest.items())
           if provider in {r["provider"] for r in records} and (support.today() - date.fromisoformat(f"{end}-01")).days > 730]
    if old:
        warnings.append(f"STALE: the newest figures are more than two years old for {', '.join(old)}.")
    used = [newest[p] for p in {r["provider"] for r in records}] or list(newest.values())
    extra.update(latest_data=max(used), **counts, newest_month_by_provider=dict(sorted(newest.items())), note=f"{note} {AREA_NOTE}")
    return shown, support.finish(extra, warnings, skipped), columns


def wanted_layer(records: list[dict[str, Any]], field: str, args: Any) -> list[dict[str, Any]]:
    return [r for r in records if r[field] == LAYERS[args.layer]] if args.layer else records


def cmd_downtime(args):
    skipped: list[str] = []
    rows, extra = load("quality", ("19(iii)", "20(iii)"), skipped)
    everything = monthly(rows, DOWNTIME, {"layer": "CATEGORY2"}, skipped)
    records, warnings = period(wanted_layer(pick(everything, args), "layer", args), args)
    extra["units"] = "minutes in the month; averages are minutes per connection across all connections in the area"
    note = ("Layer 1 is the fibre line; layer 2 is the service carried over it. The average counts every connection, so most had no cut "
            "and a few had long ones.")
    return answer(records, everything, extra, args, warnings, skipped, (
        "provider", "area", "month", "layer", "average_unplanned_minutes_per_connection", "average_unplanned_minutes_excluding_force_majeure", "average_connections"), note)


def cmd_faults(args):
    skipped: list[str] = []
    rows, extra = load("quality", ("19(ii)", "20(ii)"), skipped)
    everything = monthly(rows, FAULTS, {"fault_location": "CATEGORY3"}, skipped)
    records, warnings = period(wanted_layer(pick(everything, args), "fault_location", args), args)
    extra["units"] = "number of faults in the month; percentages are of the provider's own faults"
    note = ("The source gives the share of faults fixed in the expected time or still open after 2 calendar days, not hours to repair. "
            "ONT is the box on the wall. 'No fault found' is a report that was not a fault of the provider's network. A blank share usually means no faults that month.")
    return answer(records, everything, extra, args, warnings, skipped, (
        "provider", "area", "month", "fault_location", "faults", "faults_per_100_connections", "restored_within_expected_time_percent", "not_restored_within_2_days_percent"), note)


def cmd_connections(args):
    skipped: list[str] = []
    rows, extra = load("quality", ("19(i)", "20(i)"), skipped)
    everything = monthly(rows, PROVISIONING, {"layer": "CATEGORY2", "order_type": "CATEGORY3"}, skipped)
    records, warnings = period(wanted_layer(pick(everything, args), "layer", args), args)
    names = {name for name, _ in PROVISIONING.values()}
    records = [{**r, "median_days": None} if r["connections_provisioned"] == 0 else r for r in records]  # Chorus writes 0 days where nothing was connected
    full = [r for r in records if any(r[name] is not None for name in names)]
    extra.update(units="days from order to connection (median); share of orders in percent", records_with_no_figures=len(records) - len(full))
    note = "The median is blank where nothing was connected. 'Intact' means the premises already had fibre installed. Months with no figures at all for an order type are left out and counted."
    return answer(full, everything, extra, args, warnings, skipped, (
        "provider", "area", "month", "layer", "order_type", "median_days", "connections_provisioned", "met_agreed_date_percent"), note)


def cmd_premises(args):
    skipped: list[str] = []
    rows, extra = load("finance", ("12(i)",), skipped)
    records = []
    for row in rows:
        found = re.fullmatch(r"(Current Year|(\d+) Year Forecast)\|Premises Passed", row["DESCRIPTION"], re.I)
        if not found:
            continue
        value = number(row["VALUE"])
        label = f"{row['COMPANY']} {row['CATEGORY1']} {row['OBS_MONTH']} premises"
        try:
            when = date.fromisoformat(row["OBS_MONTH"]).isoformat()
        except ValueError:
            when = None
        if when is None or value is None or value < 0 or row["UNITS"] != "No.":
            skipped.append(label)
            continue
        area = TOTAL if row["CATEGORY1"].casefold() == "total" else row["CATEGORY1"]
        records.append({"provider": row["COMPANY"], "area": area, "as_at": when, "month": when[:7], "premises_passed": tidy(value),
                        "kind": f"forecast for {found.group(2)} years later" if found.group(2) else "actual"})
    if not any(r["kind"] == "actual" for r in records):
        raise changed("the finance file no longer has actual premises passed")
    everything = records
    if args.area and support.fold(args.area) in ("total", "all areas"):
        args.area = None
        records = [r for r in records if r["area"] == TOTAL]
    records = pick(records, args)
    if not args.forecast:
        records = [r for r in records if r["kind"] == "actual"]
    if not args.all_years:
        latest = {p: max(r["month"] for r in records if r["provider"] == p) for p in {r["provider"] for r in records}}
        records = [r for r in records if r["month"] == latest[r["provider"]]]
    extra["units"] = "premises the network passes, as published (some figures are estimates with decimals)"
    note = (f"Premises passed can be connected; they are not connections or customers. '{TOTAL}' is the provider's own total, so do not add it to the areas. "
            "Two providers may pass the same premises, so do not add providers together.")
    records = [dict(r) for r in records]
    shown, meta, columns = answer(records, everything, extra, args, [], skipped, ("provider", "area", "as_at", "kind", "premises_passed"), note)
    for record in shown:
        del record["month"]
    return shown, meta, columns


def cmd_areas(args):
    skipped: list[str] = []
    rows, extra = load("quality", ("19(iii)", "20(iii)"), skipped)
    found: dict[tuple[str, str], list[str]] = {}
    for row in rows:
        found.setdefault((row["COMPANY"], row["CATEGORY1"]), []).append(row["OBS_MONTH"][:7])
    records = [{"provider": p, "area": a, "first_month": min(months), "last_month": max(months)} for (p, a), months in sorted(found.items())]
    shown, counts = support.page(records, None)
    extra.update(latest_data=max(r["last_month"] for r in records), **counts, note=AREA_NOTE)
    return shown, support.finish(extra, [], skipped), ("provider", "area", "first_month", "last_month")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, summary: str, layers: Iterable[str] = ()) -> Any:
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name == "areas":
            return command
        command.add_argument("--area", help="town or area name; see the areas command")
        command.add_argument("--provider", help="Chorus, Enable, Northpower or Tuatahi")
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        if layers:
            command.add_argument("--layer", type=str.lower, choices=tuple(layers), help="1 the fibre line, 2 the service on it, ont the box on the wall, none no fault found")
            command.add_argument("--months", type=positive, help="newest months for each provider (default 12)")
            command.add_argument("--from", dest="start", type=month, help="first month, YYYY-MM")
            command.add_argument("--to", dest="end", type=month, help="last month, YYYY-MM")
        return command

    add("downtime", cmd_downtime, "minutes of downtime by area and month", ("1", "2"))
    add("faults", cmd_faults, "faults, and the share fixed in time, by area and month", ("1", "2", "ont", "none"))
    add("connections", cmd_connections, "how long new connections took, by area and month", ("1", "2"))
    premises = add("premises", cmd_premises, "premises the network passes, by area")
    premises.add_argument("--all-years", action="store_true", help="every year, not only the newest")
    premises.add_argument("--forecast", action="store_true", help="add the providers' forecasts")
    add("areas", cmd_areas, "list the reporting areas of each provider")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
