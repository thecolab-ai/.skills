#!/usr/bin/env python3
"""Yearly notifiable-disease cases and weekly COVID-19 wastewater levels from PHF Science."""
from __future__ import annotations

import argparse
import re
from datetime import date, timedelta
from typing import Any

import surveillance as source
from support import ArgumentParser, SkillError, fold, limit_rows, match_name, positive_int, run, stale_warning

BASE_META = {
    "source_url": source.disease_file(None),
    "publisher": "New Zealand Institute for Public Health and Forensic Science (PHF Science)",
    "licence": "CC BY 4.0",
    "attribution": "Notifiable Diseases Intelligence Dashboard, https://github.com/ESR-NZ/NZ_notifiablediseases_data",
    "note": (
        "Yearly totals of reported cases, not all infections. They cannot show whether there is an outbreak now. "
        "Not medical advice: for symptoms or vaccination contact Healthline 0800 611 116 or your GP."
    ),
}
ALIASES = {
    "whooping cough": "Pertussis",
    "tb": "Tuberculosis disease",
    "monkeypox": "Mpox",
    "e coli": "VTEC/STEC infection",
    "vtec": "VTEC/STEC infection",
    "stec": "VTEC/STEC infection",
    "polio": "Poliomyelitis",
    "hib": "Haemophilus influenzae type b",
    "legionnaires disease": "Legionellosis",
    "legionnaires": "Legionellosis",
    "strep a": "Invasive group A streptococcal infection",
    "salmonella": "Salmonellosis",
    "campylobacter": "Campylobacteriosis",
    "listeria": "Listeriosis",
    "typhoid": "Typhoid fever",
}
NOT_HERE = {
    "covid": "COVID-19 case counts are not in this data; use the wastewater command for COVID-19 levels in sewage",
    "covid 19": "COVID-19 case counts are not in this data; use the wastewater command for COVID-19 levels in sewage",
    "flu": "influenza is not in this data",
    "influenza": "influenza is not in this data",
    "rsv": "RSV is not in this data",
}


def current_date() -> date:
    return date.today()


def finish_disease_meta(rows: list[dict[str, Any]], by: str | None, meta: dict[str, Any]) -> int:
    latest = max(row["year"] for row in rows)
    meta["source_url"] = source.disease_file(by)
    meta["latest_data"] = str(latest)
    # The 2025 file arrived in October 2026, so year N is expected before the end of N + 1.
    warning = stale_warning(date(latest, 12, 31), 731, current_date(), "end of the newest year in the file")
    if warning:
        meta.setdefault("warnings", []).append(warning)
    return latest


def cmd_diseases(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    rows = source.read_diseases(None)
    latest = finish_disease_meta(rows, None, meta)
    years: dict[str, list[int]] = {}
    for row in rows:
        years.setdefault(row["disease"], []).append(row["year"])
    return [
        {"disease": name, "first_year": min(found), "latest_year": max(found), "in_newest_year": max(found) == latest}
        for name, found in sorted(years.items())
    ]


def group_order(text: str | None) -> tuple[int, str]:
    match = re.match(r"\d+", text or "")
    return (int(match.group()) if match else 0, text or "")


def cmd_cases(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    if args.year and (args.start or args.end):
        raise SkillError(2, "use --year or --from/--to, not both")
    if fold(args.disease) in NOT_HERE:
        raise SkillError(2, NOT_HERE[fold(args.disease)])
    by = "district" if args.district else args.by
    if args.district and args.by not in (None, "district"):
        raise SkillError(2, f"this skill does not split one district by {args.by}; drop --district or --by")
    rows = source.read_diseases(by)
    latest = finish_disease_meta(rows, by, meta)
    name = match_name(args.disease, [row["disease"] for row in rows], "disease", ALIASES)
    all_years = sorted({row["year"] for row in rows})
    groups = {row["group"] for row in rows}
    if args.district:
        groups = {match_name(args.district, [str(group) for group in groups], "district")}
    if args.year:
        start = end = args.year
    elif args.start or args.end:
        start, end = args.start or all_years[0], args.end or latest
    else:
        start, end = (latest, latest) if by and not args.district else (all_years[0], latest)
    if start > end:
        raise SkillError(2, "--from must not be after --to")
    if start < all_years[0] or end > latest:
        raise SkillError(2, f"years run from {all_years[0]} to {latest}; {start} to {end} is outside that")
    chosen = [row for row in rows if row["disease"] == name and row["group"] in groups and start <= row["year"] <= end]
    expected = len(groups) * (end - start + 1)
    if len(chosen) != expected:
        meta.setdefault("warnings", []).append(
            f"PARTIAL: the source has {len(chosen)} of the {expected} rows expected here. A missing row is not a zero."
        )
    chosen.sort(key=lambda row: (row["year"], group_order(row["group"])))
    meta["population"] = "people in New Zealand reported as cases to the national surveillance system (EpiSurv)"
    meta["units"] = "case_count is a count of reported cases in the calendar year; rate_per_100000 is cases per 100,000 people"
    if by == "district":
        meta["district_basis"] = "former district health board areas"
    records = []
    for row in chosen:
        record = {"disease": name, "year": row["year"]}
        if by:
            record[by] = row["group"]
        record |= {"case_count": row["case_count"], "rate_per_100000": row["rate"], "rate_status": row["rate_status"]}
        records.append(record)
    return limit_rows(records, args.limit, meta)


def cmd_wastewater(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    url, rows = source.read_wastewater(bool(args.region))
    newest = max(row["week_ending"] for row in rows)
    meta["source_url"] = url
    meta["latest_data"] = newest.isoformat()
    meta["attribution"] = (
        "COVID-19 Data Repository by the New Zealand Institute for Public Health and Forensic Science Ltd, "
        "https://github.com/ESR-NZ/covid_in_wastewater"
    )
    meta["population"] = "people living in the sewage catchments tested that week, not everyone in the area"
    meta["units"] = "SARS-CoV-2 genome copies per person per day, average for the week ending on the date shown (Monday to Sunday)"
    meta["note"] = (
        "Virus level in sewage, not a number of cases or infected people. "
        "Not medical advice: for symptoms or vaccination contact Healthline 0800 611 116 or your GP."
    )
    warnings = [stale_warning(newest, 28, current_date(), "newest week in the file")]
    if args.region:
        area = match_name(args.region, [row["area"] for row in rows], "region")
        rows = [row for row in rows if row["area"] == area]
        last = rows[-1]["week_ending"]
        meta["latest_data"] = last.isoformat()
        if last < newest:
            warnings.append(f"STALE: testing data for {area} stops at {last}, while other regions run to {newest}. This is not a current level.")
    shown = rows[-args.weeks:]
    if len(shown) < args.weeks:
        warnings.append(f"PARTIAL: only {len(shown)} of the {args.weeks} weeks asked for exist.")
    span = (shown[-1]["week_ending"] - shown[0]["week_ending"]) // timedelta(days=7) + 1
    if span != len(shown):
        warnings.append(f"PARTIAL: {span - len(shown)} week(s) in this period have no result.")
    unknown = sum(row["sites"] is None for row in shown) if args.region else 0
    if unknown:
        warnings.append(f"The source doesn't say how many sites were tested in {unknown} of these weeks.")
    meta["warnings"] = [warning for warning in warnings if warning]
    if not meta["warnings"]:
        del meta["warnings"]
    return [
        {
            "area": row["area"],
            "week_ending": row["week_ending"].isoformat(),
            "genome_copies_per_person_per_day": row["level"],
            "population_covered": row["population_covered"],
            **({"sites": row["sites"]} if args.region else {}),
        }
        for row in shown
    ]


def year(value: str) -> int:
    if not re.fullmatch(r"20[0-9]{2}", value):
        raise argparse.ArgumentTypeError("must be a year such as 2025")
    return int(value)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="PHF Science notifiable diseases and COVID-19 wastewater levels")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    add("diseases", cmd_diseases, "list the diseases and the years held")
    cases = add("cases", cmd_cases, "reported cases and rates by year")
    cases.add_argument("disease", help="disease name, for example measles or whooping cough")
    cases.add_argument("--by", choices=("age", "sex", "ethnicity", "district"), help="split the newest year, or the years asked for")
    cases.add_argument("--district", help="one former DHB area across the years")
    cases.add_argument("--year", type=year, help="one year")
    cases.add_argument("--from", dest="start", type=year, help="first year")
    cases.add_argument("--to", dest="end", type=year, help="last year")
    cases.add_argument("--limit", type=positive_int, default=100, help="most rows to return (default 100)")
    wastewater = add("wastewater", cmd_wastewater, "weekly COVID-19 levels in sewage")
    wastewater.add_argument("--region", help="one region (default: national)")
    wastewater.add_argument("--weeks", type=positive_int, default=12, help="newest weeks to show (default 12)")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, BASE_META)


if __name__ == "__main__":
    raise SystemExit(main())
