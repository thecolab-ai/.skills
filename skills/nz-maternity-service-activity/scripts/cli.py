#!/usr/bin/env python3
"""Where and how people give birth in New Zealand, and who provides primary maternity care."""
from __future__ import annotations

import argparse
import csv
import io
from datetime import date
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, pick, run, same, show, year_label

PUBLISHER = "Te Whatu Ora - Health New Zealand, via Figure.NZ"
LICENCE = "CC BY 4.0"
YEARS = r"\d{4}[–-]\d{4}"
TABLES = {
    "place": ("births maternity district", rf"Maternity - Birth place by health district of residence {YEARS}",
              {"title": "Maternity - Birth place by health district of residence 2008–2024",
               "table_url": "https://figure.nz/table/Z01AVVAA8iA6cE4A",
               "dataset": "Report on Maternity: Birth place by district over time 2024", "released": "2025-12-18"}),
    "birth-type": ("births maternity district", rf"Maternity - Birth type by health district {YEARS}",
                   {"title": "Maternity - Birth type by health district 2008–2024",
                    "table_url": "https://figure.nz/table/VqJFLDr9x8iW5Q5u",
                    "dataset": "Report on Maternity: Birth type by district over time 2024", "released": "2025-12-18"}),
    "carer": ("maternity primary care provider",
              rf"Maternity - Primary Maternity Care provider by age group, ethnic group, health district, parity, and deprivation quintile {YEARS}",
              {"title": "Maternity - Primary Maternity Care provider by age group, ethnic group, health district, parity, and deprivation quintile 2008–2024",
               "table_url": "https://figure.nz/table/ar8S5eYJq7L7vyPS",
               "dataset": "Report on Maternity: Primary maternity care by care provider, year, and demographics 2024", "released": "2025-12-18"}),
}
NUMBERS = ("Number", "Denominator", "Percentage", "Lower Int Perc", "Upper Int Perc")
PLACE = "Facility Type (Place Of Birth)"
NZ = "New Zealand"
WHOLE = {"total": NZ, "NZ": NZ, "national": NZ}
CARERS = {"LMC": "lead maternity carer (LMC)", "DHB": "hospital district (DHB)", "Unknown": "unknown"}
SPLITS = {"district": "dhb", "ethnicity": "ethnicity", "age": "age group", "deprivation": "deprivation", "parity": "parity"}
NAMES = {"Maori": "Māori", "Pacific": "Pacific peoples", "Asian": "Asian (excluding Indian)", "Euro/Oth": "European or Other"}
ABSENT = "the source has no row for this combination"
CAVEATS = ["The district is where the person lives, not where they gave birth. One birth is one person giving birth to a live baby, also with twins.",
           "Hospital coding changed on 1 July 2019 and primary care claim rules on 29 November 2021, so changes around then may not be real."]
Row = dict[str, str]


def read(command: str, columns: tuple[str, ...]) -> tuple[list[Row], dict[str, Any], list[str], Reader]:
    query, title, known = TABLES[command]
    edition, warnings = tablekit.figure_edition(query, title, "Te Whatu Ora - Health New Zealand", known)
    try:
        text = tablekit.fetch(edition["table_url"] + "/download-source-dataset").decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Failure(6, "source schema changed: the download is not a UTF-8 text file") from exc
    sheet = csv.DictReader(io.StringIO(text))
    missing = {"Year", *columns, *NUMBERS} - set(sheet.fieldnames or [])
    if missing:
        raise Failure(6, f"source schema changed: the file has no column {', '.join(sorted(missing))}")
    rows, reader = [], Reader()
    for n, row in enumerate(sheet, 2):
        if any(row.get(name) is None for name in ("Year", *columns, *NUMBERS)) or year_label(row["Year"]) is None:
            reader.skip(f"line {n}", "incomplete row")
            continue
        rows.append({key: str(value).strip() for key, value in row.items() if key})
    if not rows:
        raise Failure(6, "source schema changed: the file has no rows")
    return rows, edition, warnings, reader


def values(row: Row | None, where: str, reader: Reader) -> dict[str, Any] | None:
    if row is None:
        return {"value": None, "unit": "births", "note": ABSENT}
    got = {name: reader.number(f"{where}, {name}", row[name]) for name in NUMBERS}
    if None in got.values():
        return None
    number, whole, percent, low, high = (got[name][0] for name in NUMBERS)  # type: ignore[index]
    if number is None or whole is None or percent is not None and not (0 <= percent <= 100 and number <= whole):
        reader.skip(where, "number, denominator and percentage do not fit together")
        return None
    return {"value": number, "unit": "births", "denominator": whole, "percent": percent, "percent_low": low, "percent_high": high,
            **({"note": "the source gives no percentage"} if percent is None else {})}


def district_of(row: Row) -> str:
    return NZ if row["District"] == "total" else row["District"]


def choose_districts(rows: list[Row], asked: str | None) -> list[str]:
    names = list(dict.fromkeys(district_of(row) for row in rows))
    if NZ not in names:
        raise Failure(6, "source schema changed: the file has no New Zealand total")
    if asked is None:
        return [NZ]
    if same(asked) == "all":
        return [name for name in names if name != NZ] + [NZ]
    return [pick(names, asked, "health district", WHOLE)]


def answer(command, records, line, edition, warnings, reader, last_year, notes) -> Answer:
    end = date(last_year, 12, 31)
    warnings = warnings + tablekit.overdue(end, 725, "tewhatuora.shinyapps.io/report-on-maternity-web-tool/ (open it by hand)")
    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"calendar year {last_year}", warnings=warnings, skipped=reader.skipped, notes=notes,
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def tail(r: dict[str, Any]) -> str:
    if r["value"] is None:
        return f"no figure ({r['note']})"
    percent = f" ({r['percent']}%)" if r["percent"] is not None else ""
    return f"{show(r['value'])} of {show(r['denominator'])}{percent}"


def place(args: argparse.Namespace) -> Answer:
    rows, edition, warnings, reader = read("place", (PLACE, "District"))
    years = sorted({int(row["Year"]) for row in rows})
    chosen, districts = choose_years(args, years), choose_districts(rows, args.district)
    places = list(dict.fromkeys(row[PLACE] for row in rows))
    if args.place is not None:
        places = [pick(places, args.place, "place of birth")]
    at = {(int(row["Year"]), district_of(row), row[PLACE]): row for row in rows}
    records = []
    for year in chosen:
        for district in districts:
            for where in places:
                got = values(at.get((year, district, where)), f"{district}, {where}, {year}", reader)
                if got:
                    records.append({"year": year, "district_of_residence": district, "place_of_birth": where, **got})
    return answer("place", records, lambda r: f"{r['year']}  {r['district_of_residence']}, {r['place_of_birth']}: {tail(r)}",
                  edition, warnings, reader, years[-1], CAVEATS)


def birth_type(args: argparse.Namespace) -> Answer:
    rows, edition, warnings, reader = read("birth-type", ("Type", "Birth Type", "District"))
    years = sorted({int(row["Year"]) for row in rows})
    chosen, districts = choose_years(args, years), choose_districts(rows, args.district)
    kinds = dict.fromkeys((row["Type"], row["Birth Type"]) for row in rows)
    parents = [kind for kind, group in kinds if group == "all birth types"]
    if len(parents) != 4 or len({kind for kind, _ in kinds}) != len(kinds):
        raise Failure(6, "source schema changed: the birth types are not grouped as expected")
    order = [pair for parent in parents for pair in kinds if parent in pair and (pair[0] == parent or pair[1] == parent)]
    order.sort(key=lambda pair: (parents.index(pair[0] if pair[0] in parents else pair[1]), pair[0] not in parents))
    order += [pair for pair in kinds if pair not in order]
    if args.type is not None:
        wanted = pick([kind for kind, _ in order], args.type, "birth type",
                      {"caesarean": "caesarean section", "caesareans": "caesarean section", "c-section": "caesarean section",
                       "instrumental": "instrumental vaginal birth", "spontaneous": "spontaneous vaginal birth",
                       "assisted": "assisted birth", "vacuum": "vacuum only", "forceps": "forceps only"})
        order = [pair for pair in order if wanted in pair]
    at = {(int(row["Year"]), district_of(row), row["Type"]): row for row in rows}
    records = []
    for year in chosen:
        for district in districts:
            for kind, group in order:
                got = values(at.get((year, district, kind)), f"{district}, {kind}, {year}", reader)
                if got:
                    records.append({"year": year, "district_of_residence": district, "birth_type": kind,
                                    **({"within": group} if kind not in parents and kind != "unknown" else {}), **got})
    return answer("birth-type", records, lambda r: f"{r['year']}  {r['district_of_residence']}, {r['birth_type']}"
                  + (f" (within {r['within']})" if "within" in r else "") + f": {tail(r)}", edition, warnings, reader, years[-1],
                  ["A type with 'within' is already counted in that wider type. Births of unknown type are outside the denominator.", *CAVEATS])


def carer(args: argparse.Namespace) -> Answer:
    rows, edition, warnings, reader = read("carer", ("Primary Care Provider", "Trimester At First Registration", "Cat", "Subcat"))
    rows = [row for row in rows if same(row["Trimester At First Registration"]) == "all trimesters"]
    split = [row for row in rows if row["Cat"] == SPLITS[args.by]]
    if not split or not {"LMC", "DHB"} <= {row["Primary Care Provider"] for row in split}:
        raise Failure(6, f"source schema changed: the file has no rows by {args.by}, or the carers have new names")
    years = sorted({int(row["Year"]) for row in split})
    chosen = choose_years(args, years)
    groups = list(dict.fromkeys(row["Subcat"] for row in split))
    if args.by != "district":
        groups.sort(key=lambda group: (group != "<20", group in NAMES, group))
    shown = {group: NAMES.get(group, group) for group in groups}
    if args.group is not None:
        name = pick(list(shown.values()), args.group, "group", {"European": "European or Other", "Pacific": "Pacific peoples"})
        groups = [group for group in groups if shown[group] == name]
    carers = [name for name in CARERS] + [c for c in dict.fromkeys(row["Primary Care Provider"] for row in split) if c not in CARERS]
    at = {(int(row["Year"]), row["Subcat"], row["Primary Care Provider"]): row for row in split}
    records = []
    for year in chosen:
        for group in groups:
            for who in carers:
                got = values(at.get((year, group, who)), f"{shown[group]}, {who}, {year}", reader)
                if got:
                    records.append({"year": year, args.by: shown[group], "carer": CARERS.get(who, who), **got})
    explain = {"deprivation": ["Quintile 1 is the least deprived, 5 the most."], "parity": ["Parity is the number of earlier births."],
               "ethnicity": ["Each person is in one ethnic group only."]}.get(args.by, [])
    return answer("carer", records, lambda r: f"{r['year']}  {args.by} {r[args.by]}, {r['carer']}: {tail(r)}",
                  edition, warnings, reader, years[-1], explain + CAVEATS)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("place", help="births at home and in primary, secondary and tertiary facilities")
    one.add_argument("--place", help="home, primary, secondary or tertiary; default: each")
    two = sub.add_parser("birth-type", help="spontaneous, assisted, instrumental and caesarean births")
    two.add_argument("--type", help="a birth type, such as caesarean, emergency caesarean or forceps; default: each")
    three = sub.add_parser("carer", help="who provided primary maternity care")
    three.add_argument("--by", choices=tuple(SPLITS), default="district")
    three.add_argument("--group", help="one district, ethnic group, age group, quintile or parity")
    for command in (one, two):
        command.add_argument("--district", help="a health district of residence, or all; default: New Zealand")
    for command, handler in ((one, place), (two, birth_type), (three, carer)):
        add_years(command, "calendar year")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=handler)
    return run(argv, parser, lambda args: args.handler(args), TABLES["place"][2]["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
