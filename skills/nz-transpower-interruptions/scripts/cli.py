#!/usr/bin/env python3
"""Yearly interruptions and availability of Transpower's grid equipment, from Commerce Commission disclosures."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

import support
from disclosures import given, stream
from support import ArgumentParser, SkillError, changed, choices, fold, number, positive, run, tidy, year

PAGE = ("https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-transmission/"
        "information-disclosed-by-transpower/")
NAME = "nz-transpower-interruptions"
COLUMNS = ("DISC_YR", "SECTION", "CATEGORY", "SUB_CATEGORY", "DESCRIPTION", "OBS_YR", "UNITS", "VALUE")
MEASURES = {
    "number unplanned interruptions": "unplanned_interruptions",
    "number planned interruptions": "planned_interruptions",
    "unplanned unserved energy mwh": "unplanned_unserved_mwh",
    "planned unserved energy mwh": "planned_unserved_mwh",
    "unplanned unavailability %": "unplanned_unavailability_percent",
    "planned unavailability %": "planned_unavailability_percent",
    "number of interruptions <1 min": "interruptions_under_1_minute",
    "number of outages <1 min": "outages_under_1_minute",
}
COUNTED = ("unplanned_interruptions", "planned_interruptions", "interruptions_under_1_minute")
CLASSES = {"circuit": "CCT", "cable": "CBL", "transformer": "TF", "shunt": "Shunt", "hvdc": "HVDC"}
YEAR_NOTE = "A disclosure year is the 12 months to 30 June of that year."
ASSET_NOTE = (f"{YEAR_NOTE} An interruption is a loss of supply; equipment can be unavailable without one. The same event can be counted against more than "
              "one piece of equipment, so do not add equipment together.")
ASSET_COLUMNS = ("equipment", "class", "disclosure_year", "unplanned_interruptions", "planned_interruptions", "unplanned_unserved_mwh",
                 "interruptions_under_1_minute", "outages_under_1_minute", "unplanned_unavailability_percent", "planned_unavailability_percent")


def load(section: str, skipped: list[str]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    page_html = support.fetch_page(PAGE, "Transpower_ID_")
    urls = support.links(page_html, PAGE, r"/Transpower_ID_Full_[^/]*csv\.gz$")
    if len(urls) != 1:
        raise changed(f"expected one Transpower disclosure file on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    rows = [row for row in stream(body, "the Transpower file", COLUMNS, skipped) if row["SECTION"].startswith(f"{section}:")]
    if not rows:
        raise changed(f"the Transpower file has no rows for schedule {section}")
    release = re.search(r"_(20\d\d\.\d+\.v\d+)\.", urls[0])
    return rows, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "file_release": release.group(1) if release else None}


def finish(extra: dict[str, Any], newest: int, warnings: list[str], skipped: list[str]) -> dict[str, Any]:
    end = date(newest, 6, 30)
    if (support.today() - end).days > 800:
        warnings.append(f"STALE: the newest disclosure year ended on {end.isoformat()}.")
    extra["latest_data"] = end.isoformat()
    return support.finish(extra, warnings, skipped)


def valid_year(value: float | None) -> bool:
    return value is not None and value.is_integer() and 1900 <= value <= support.today().year


def equipment(rows: list[dict[str, str]], skipped: list[str]) -> list[dict[str, Any]]:
    """One record for each piece of equipment and year, with a field for every measure."""
    table: dict[tuple[str, int], dict[str, Any]] = {}
    seen = set()
    for row in rows:
        field = MEASURES.get(" ".join(row["CATEGORY"].split()).casefold())
        if row["DESCRIPTION"].startswith("Index Measures") or not field:
            continue  # averages for a whole class of equipment
        label = f"{row['DESCRIPTION']} {row['DISC_YR']} {row['CATEGORY']}"
        value, when = number(row["VALUE"]), number(row["DISC_YR"])
        unit = "MWh" if field.endswith("_mwh") else "proportion" if field.endswith("_percent") else "No."
        if not valid_year(when) or row["UNITS"] != unit or not given(row["DESCRIPTION"]) or (value is not None and value < 0) or (value is None and given(row["VALUE"])):
            skipped.append(label)
            continue
        seen.add(field)
        key = (row["DESCRIPTION"].strip(), int(when))
        entry = table.setdefault(key, {"equipment": key[0], "class": row["SUB_CATEGORY"], "disclosure_year": key[1],
                                       **{name: None for name in MEASURES.values()}, "conflicts": {}})
        held = entry["conflicts"].setdefault(field, [])
        if value is not None and tidy(value) not in held:
            held.append(tidy(value))
        entry[field] = held[0] if len(held) == 1 else None
    if missing := set(MEASURES.values()) - seen:
        raise changed(f"schedule G5(i) no longer has: {', '.join(sorted(missing))}")
    for entry in table.values():
        entry["conflicts"] = {field: held for field, held in entry["conflicts"].items() if len(held) > 1}
    return list(table.values())


def parts(code: str) -> list[str]:
    """Letters and numbers of a code apart, because the source writes both HEN-HEP-1 and HEN-HEP1."""
    return re.findall(r"[a-z]+|[0-9]+", fold(code))


def find(query: str, codes: set[str]) -> set[str]:
    """The code itself in any spelling, or every code that has all the parts asked for, in any order."""
    wanted = parts(query)
    exact = {code for code in codes if parts(code) == wanted}
    hits = exact or {code for code in codes if wanted and set(wanted) <= set(parts(code))}
    if not hits:
        near = {code for code in codes if any(len(w) >= 3 and w[:3] in parts(code) for w in wanted)}
        hint = f"Codes with a similar start: {choices(near)}" if near else f"Examples: {choices(sorted(codes)[::25])}"
        raise SkillError(2, f"no equipment code matches {query!r}. The source uses codes such as HEN-MPE-1 (three-letter site codes), not place names. {hint}")
    return hits


def years(records: list[dict[str, Any]], args: Any, field: str) -> tuple[list[dict[str, Any]], int]:
    first, newest = min(r[field] for r in records), max(r[field] for r in records)
    if args.year and not first <= args.year <= newest:
        raise SkillError(2, f"the years published here run from {first} to {newest}")
    if args.year and args.all_years:
        raise SkillError(2, "use --year or --all-years, not both")
    return [r for r in records if args.all_years or r[field] == (args.year or newest)], newest


def cmd_equipment(args):
    skipped: list[str] = []
    rows, extra = load("G5(i)", skipped)
    everything = equipment(rows, skipped)
    records, newest = years(everything, args, "disclosure_year")
    warnings = []
    if args.command == "asset":
        codes = find(args.code, {r["equipment"] for r in everything})
        records = [r for r in records if r["equipment"] in codes]
        absent = sorted(codes - {r["equipment"] for r in records})
        if absent:
            reported = [f"{code} (reported {min(ys)} to {max(ys)})" for code in absent
                        for ys in [[r["disclosure_year"] for r in everything if r["equipment"] == code]]]
            warnings.append(f"Not reported for {args.year or newest}: {'; '.join(reported[:10])}{' ...' if len(reported) > 10 else ''}.")
    else:
        if args.kind:
            records = [r for r in records if r["class"].startswith(CLASSES[args.kind])]
        if args.interrupted:
            records = [r for r in records if any(r[name] for name in COUNTED)]
    records.sort(key=lambda r: (r["equipment"], -r["disclosure_year"]))
    shown, counts = support.page(records, args.limit)
    answer = []
    for record in shown:
        record = dict(record)
        conflicts = record.pop("conflicts")
        name = f"{record['equipment']} {record['disclosure_year']}"
        for field, held in conflicts.items():
            warnings.append(f"CONFLICT: the source gives {' and '.join(map(str, sorted(held)))} for {name} {field}; it is left blank.")
        for field in ("planned_unavailability_percent", "unplanned_unavailability_percent"):
            if (record[field] or 0) > 100:
                warnings.append(f"DOUBTFUL: {name} {field} is published as {record[field]}, which is above 100 percent.")
        answer.append(record)
    extra.update(counts, units="interruptions and outages: number in the year; unserved energy: MWh; unavailability: values as published under %, although the file labels the unit proportion", note=ASSET_NOTE)
    if any(text.startswith("CONFLICT") for text in warnings):
        extra["complete"] = False
    return answer, finish(extra, newest, warnings, skipped), ASSET_COLUMNS


def yearly(rows: list[dict[str, str]], names: dict[str, str], skipped: list[str]) -> list[dict[str, Any]]:
    """Each year's figure from the newest disclosure that gives it. Later disclosures restate earlier years."""
    held: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        head = {name: row[column].strip().rstrip("*") for name, column in names.items()}
        label = f"{' '.join(head.values())} {row['OBS_YR']}"
        when, disclosed, value = number(row["OBS_YR"]), number(row["DISC_YR"]), number(row["VALUE"])
        if value is None and not given(row["VALUE"]):
            continue
        if not valid_year(when) or not valid_year(disclosed) or when > disclosed or value is None or value < 0:
            skipped.append(label)
            continue
        head = {name: text[:1].upper() + text[1:].lower() if name == "events" else text for name, text in head.items()}
        key = (int(when), *head.values())
        entry = {"year": int(when), **head, "value": tidy(value), "unit": row["UNITS"], "disclosure_year": int(disclosed)}
        old = held.get(key)
        if old and old["disclosure_year"] == entry["disclosure_year"] and old["value"] != entry["value"]:
            raise changed(f"the source has two different figures for {label}")
        if not old or old["disclosure_year"] < entry["disclosure_year"]:
            held[key] = entry
    if not held:
        raise changed("the schedule has no figures")
    return sorted(held.values(), key=lambda r: -r["year"])


def cmd_national(args):
    skipped: list[str] = []
    rows, extra = load("G4(i)", skipped)
    records, newest = years(yearly([r for r in rows if r["CATEGORY"] == "Actual performance"], {"measure": "SUB_CATEGORY"}, skipped), args, "year")
    shown, counts = support.page(records, None)
    extra.update(counts, note=f"{YEAR_NOTE} Unavailability is labelled (%) by the source but its unit is a proportion: 0.00034 is 0.034 percent. "
                 "One system minute is the energy the whole grid carries in one minute at peak demand. Each year is taken from the newest disclosure that gives it.")
    return shown, finish(extra, newest, [], skipped), ("year", "measure", "value", "unit", "disclosure_year")


def cmd_causes(args):
    skipped: list[str] = []
    rows, extra = load("G4(iii)", skipped)
    records, newest = years(yearly(rows, {"events": "SUB_CATEGORY", "cause": "DESCRIPTION"}, skipped), args, "year")
    if args.events:
        records = [r for r in records if r["events"].casefold().startswith(args.events)]
    shown, counts = support.page(records, None)
    extra.update(counts, units="system minutes", note=f"{YEAR_NOTE} Annual performance is underlying plus significant events, and the totals include the causes above them, so do not add "
                 "the rows together. Each year is taken from the newest disclosure that gives it.")
    return shown, finish(extra, newest, [], skipped), ("year", "events", "cause", "value", "unit", "disclosure_year")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, summary: str) -> Any:
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--year", type=year, help="year ended 30 June (default: the newest)")
        command.add_argument("--all-years", action="store_true", help="every published year")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        return command

    asset = add("asset", cmd_equipment, "figures for one circuit or other equipment")
    asset.add_argument("code", help="equipment code such as HEN-MPE-1, or site codes such as HEN or HEN-MPE")
    listing = add("list", cmd_equipment, "figures for all equipment")
    listing.add_argument("--kind", choices=tuple(CLASSES), help="only this kind of equipment")
    listing.add_argument("--interrupted", action="store_true", help="include all reported interruptions, even those under one minute")
    for command in (asset, listing):
        command.add_argument("--limit", type=positive, default=100, help="most rows to return (default 100)")
    add("national", cmd_national, "loss of supply events, system minutes and unavailability for the whole grid")
    causes = add("causes", cmd_causes, "system minutes lost by cause")
    causes.add_argument("--events", choices=("annual", "underlying", "significant"), help="only this group of events")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
