#!/usr/bin/env python3
"""Spare capacity and constraints of New Zealand's zone substations, as the lines companies disclosed them."""
from __future__ import annotations

import difflib
import re
from datetime import date
from typing import Any

import support
from disclosures import given, stream
from support import ArgumentParser, SkillError, changed, fold, matching, number, one_of, positive, run, tidy, year

PAGE = ("https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/"
        "information-disclosed-by-electricity-distributors/")
NAME = "nz-substation-capacity"
CATEGORY = "Existing Zone Substation"
COLUMNS = ("edb", "network", "disc_yr", "section", "category", "sub_category", "description", "fcast_yr", "units", "value", "text_input", "version")
FIRST_YEAR = 2025  # the form before that asked for other measures
FIGURES = {"Installed operating capacity (MVA)": "installed_capacity_mva", "Current peak load (MVA)": "peak_load_mva", "Current available capacity (MVA)": "available_now_mva",
           "Available capacity +5 yrs (MVA)": "available_in_5_years_mva", "Min. available capacity +10 yrs (MVA)": "available_in_10_years_low_mva",
           "Max. available capacity +10 yrs (MVA)": "available_in_10_years_high_mva"}
WORDS = {"Current constraint type": "constraint_now", "Forecast constraint type": "constraint_forecast", "Year of any forecast constraint": "constraint_forecast_year",
         "Constraint primary cause": "constraint_cause", "Constraint solution type": "solution", "Constraint solution progress": "solution_progress",
         "Temporary constraint solution remaining lifespan": "temporary_solution_lasts", "Current peak load period": "peak_season",
         "Current security of supply classification (type)": "security_class", "Explanation": "explanation"}
FIELDS = (*FIGURES.values(), *WORDS.values())
SUMMARY = ("company", "substation", "peak_load_mva", "installed_capacity_mva", "available_now_mva", "available_in_5_years_mva", "constraint_now", "constraint_forecast")
NOTE = ("Available capacity is the extra load at peak time before the substation would count as constrained; zero or less means there is no room. These are the company's own planning figures "
        "for the whole substation, not an offer to connect.")


def load(skipped: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """One record for each company, disclosure year and substation."""
    page_html = support.fetch_page(PAGE, "EDB_ID_Full_")
    urls = support.links(page_html, PAGE, r"/EDB_ID_Full_[^/]*csv\.gz$")
    if len(urls) != 1:
        raise changed(f"expected one full disclosure file on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    table: dict[tuple, dict[str, Any]] = {}
    for raw in stream(body, "the disclosure file", COLUMNS, skipped, only=CATEGORY):
        when = number(raw["disc_yr"])
        if raw["category"] != CATEGORY or (when is not None and when < FIRST_YEAR):
            continue
        label = f"{raw['edb']} {raw['disc_yr']} {raw['sub_category']}: {raw['description']}"
        station = " ".join(raw["sub_category"].split())
        if not given(station) or when is None or not when.is_integer() or when > support.today().year:
            skipped.append(label)
            continue
        row = table.setdefault((raw["edb"], int(when), fold(station)), {"company": raw["edb"], "disclosure_year": int(when), "substation": station, **{name: None for name in FIELDS}})
        if raw["description"] in FIGURES:
            field, text = FIGURES[raw["description"]], given(raw["value"])
            if raw["units"] != "MVA":
                if text is not None or raw["units"] != "text input":
                    skipped.append(label)
                continue  # a remark that one company put in the figure's place
            value = number(raw["value"])
            if text is not None and value is None:
                skipped.append(label)
                continue
            value = None if value is None else tidy(round(value, 3))
        elif raw["description"] in WORDS:
            field = WORDS[raw["description"]]
            value = given(raw["text_input"])
            value = None if value == "[Select one]" else value
            if field in ("constraint_now", "constraint_forecast") and value not in (None, "No constraint", "Security", "Capacity"):
                skipped.append(label)
                continue
            if field == "constraint_forecast_year" and value is None:
                value = given(raw["value"])
        else:
            continue
        if row[field] is not None and value is not None and row[field] != value:
            raise changed(f"the source has two different figures for {label}")
        row[field] = value if value is not None else row[field]
    rows = list(table.values())
    if missing := [name for name in FIELDS if all(row[name] is None for row in rows)]:
        raise changed(f"the source no longer has: {', '.join(missing)}")
    release = re.search(r"_(20\d\d[-.]\d+[-.]v?\d+)", urls[0])
    return rows, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "file_release": release.group(1).replace("-", ".") if release else None}


def select(args: Any, rows: list[dict[str, Any]], warnings: list[str]) -> list[dict[str, Any]]:
    """The rows of the wanted company and year: each company's newest unless a year is given."""
    if args.company:
        company = one_of(args.company, {r["company"] for r in rows}, "lines company")
        rows = [r for r in rows if r["company"] == company]
    newest: dict[str, int] = {}
    for row in rows:
        newest[row["company"]] = max(newest.get(row["company"], 0), row["disclosure_year"])
    if args.year:
        years = sorted({r["disclosure_year"] for r in rows})
        if args.year not in years:
            raise SkillError(2, f"the years with these measures are {', '.join(map(str, years))}; the form before 2025 asked for others")
        return [r for r in rows if r["disclosure_year"] == args.year]
    top = max(newest.values())
    if behind := [f"{name} ({when})" for name, when in sorted(newest.items()) if when < top]:
        warnings.append(f"Only older figures are published for {', '.join(behind)}.")
    if (support.today() - date(top, 3, 31)).days > 550:
        warnings.append(f"STALE: the newest disclosure is for {top}.")
    return [r for r in rows if r["disclosure_year"] == newest[r["company"]]]


def finish(rows, everything, extra, warnings, skipped, limit, columns, note=NOTE):
    odd = [f"{r['company']} {r['substation']}" for r in rows if r.get("constraint_now") not in (None, "No constraint") and (r.get("available_now_mva") or 0) > 0]
    if odd:
        warnings.append(f"DOUBTFUL: {len(odd)} substation(s) are marked constrained now although the company also gives spare capacity: {'; '.join(odd[:8])}{' ...' if len(odd) > 8 else ''}. Ask the company.")
    shown, counts = support.page(rows, limit)
    last = max(r["disclosure_year"] for r in rows or everything)
    extra.update(latest_data=f"{last}-03-31", **counts, units="MVA (megavolt-amperes)", note=note)
    return shown, support.finish(extra, warnings, skipped), columns


def cmd_substation(args):
    skipped, warnings = [], []
    rows, extra = load(skipped)
    rows = select(args, rows, warnings)
    names = {r["substation"] for r in rows}
    found = matching(re.sub(r"(?i)\s+(zone\s+)?substation$", "", args.name.strip()), names, every=True)
    if not found:
        close = {fold(name): name for name in names}
        near = [close[key] for key in difflib.get_close_matches(fold(args.name), close, 6, 0.6)]
        raise SkillError(2, f"no zone substation matches {args.name!r}" + (f". Similar names: {'; '.join(near)}" if near else ". Use 'list --company' to see the names") +
                         ". Names are the company's own, often a suburb or road; addresses cannot be searched.")
    if not args.company:
        warnings = [w for w in warnings if any(r["company"] in w for r in rows if r["substation"] in found) or "STALE" in w]
    hits = sorted((r for r in rows if r["substation"] in found), key=lambda r: (fold(r["substation"]), r["company"]))
    return finish(hits, rows, extra, warnings, skipped, args.limit, SUMMARY)


def cmd_list(args):
    skipped, warnings = [], []
    rows, extra = load(skipped)
    rows = everything = select(args, rows, warnings)
    incomplete = False
    if args.constrained:
        field = {"now": "constraint_now", "forecast": "constraint_forecast"}[args.constrained]
        if unknown := [f"{r['company']} {r['substation']}" for r in rows if r[field] is None]:
            incomplete = True
            warnings.append(f"{len(unknown)} substation(s) do not say and are left out: {'; '.join(unknown[:8])}{' ...' if len(unknown) > 8 else ''}.")
        rows = [r for r in rows if r[field] not in (None, "No constraint")]
    if args.min_available is not None:
        if unknown := [f"{r['company']} {r['substation']}" for r in rows if r["available_now_mva"] is None]:
            incomplete = True
            warnings.append(f"{len(unknown)} substation(s) give no available capacity and are left out: {'; '.join(unknown[:8])}.")
        rows = [r for r in rows if r["available_now_mva"] is not None and r["available_now_mva"] >= args.min_available]
    rows = sorted(rows, key=lambda r: (r["company"], fold(r["substation"])))
    answer = finish(rows, everything, extra, warnings, skipped, args.limit, SUMMARY)
    if incomplete:
        answer[1]["complete"] = False
    return answer


def cmd_companies(args):
    skipped, warnings = [], []
    rows, extra = load(skipped)
    rows = select(args, rows, warnings)
    out = []
    for company in sorted({r["company"] for r in rows}):
        own = [r for r in rows if r["company"] == company]
        out.append({"company": company, "disclosure_year": own[0]["disclosure_year"], "substations": len(own),
                    "constrained_now": sum(r["constraint_now"] not in (None, "No constraint") for r in own),
                    "constraint_forecast": sum(r["constraint_forecast"] not in (None, "No constraint") for r in own),
                    "not_stated": sum(r["constraint_now"] is None or r["constraint_forecast"] is None for r in own)})
    return finish(out, rows, extra, warnings, skipped, args.limit, tuple(out[0]), "Number of zone substations, counted from the companies' own entries.")


def size(raw: str) -> float:
    value = number(raw)
    if value is None or value < 0:
        raise support.argparse.ArgumentTypeError("must be a number of MVA, 0 or more")
    return value


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, func, summary in (("substation", cmd_substation, "everything disclosed about substations with this name"), ("list", cmd_list, "substations of a company, or those with a constraint"),
                                ("companies", cmd_companies, "number of substations and constraints by company")):
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        if name == "substation":
            command.add_argument("name", help="name of the substation, such as Clandeboye")
        command.add_argument("--company", help="lines company, such as Vector, Orion or Powerco")
        command.add_argument("--year", type=year, help="disclosure year, 2025 or later (default: each company's newest)")
        if name == "list":
            command.add_argument("--constrained", choices=("now", "forecast"), help="only substations with a constraint now, or forecast later")
            command.add_argument("--min-available", type=size, help="only substations with at least this many MVA available now")
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        command.add_argument("--json", action="store_true", help="machine-readable output, with every field")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
