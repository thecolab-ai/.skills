#!/usr/bin/env python3
"""Refugee Family Support Category: undecided cases, invitations, residence visas granted and arrivals."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, pick, run, same, show, year_label

PUBLISHER = "Immigration New Zealand, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Migration - Refugee Family Support Category Residence Visa applications granted Year ended June 2016–2026",
         "table_url": "https://figure.nz/table/AlKLBJqU2Y5YHSlJ",
         "dataset": "Refugee and Protection Statistics Pack June 2026", "released": "2026-06"}
CATEGORY = "refugee family support category"
STEPS = {"invited": (f"{CATEGORY} invitations to apply issued", "invitation to apply issued", "registrations"),
         "granted": (f"{CATEGORY} residence visas granted", "residence visa granted", "applications")}
TIERS = {"tier one": "Tier One", "tier two": "Tier Two", "total": "Both tiers"}
SUPPRESSED = "not published: fewer than five, counted under Other"
Rows = dict[int, dict[str, Any]]


def read() -> tuple[Rows, date, dict[str, Any], list[str]]:
    edition, warnings = tablekit.figure_edition(
        "refugee", r"Migration - Refugee Family Support Category Residence Visa applications granted Year ended June \d{4}[–-]\d{4}",
        "Immigration New Zealand", KNOWN)
    rows = tablekit.figure_workbook(edition).sheet(r"sheet1")
    for n in sorted(rows)[:15]:
        found = re.search(r"current to (\d{1,2} \w+ \d{4})", str(rows[n].get("A", "")), re.I)
        if found:
            try:
                return rows, datetime.strptime(found[1], "%d %B %Y").date(), edition, warnings
            except ValueError:
                break
    raise Failure(6, "source schema changed: the pack's 'Current to' date is missing")


def section(rows: Rows, title: str) -> list[int]:
    """The row numbers of one titled block: from the row after the title to the next empty row."""
    starts = [n for n in sorted(rows) if same(str(rows[n].get("A", ""))) == title]
    for start in starts:
        block, n = [], start + 1
        while n in rows:
            block.append(n)
            n += 1
        if len(block) >= 3:
            return block
    raise Failure(6, f"source schema changed: no table titled {title!r}")


def header(cells: dict[str, Any]) -> dict[str, int]:
    years = {col: year_label(value) for col, value in in_order(cells) if col != "A"}
    return years if len(years) > 1 and None not in years.values() else {}  # type: ignore[return-value]


def answer(records, line, edition, warnings, reader, end, latest, notes) -> Answer:
    warnings = warnings + tablekit.overdue(end, 455, "www.immigration.govt.nz/about-us/research-and-statistics/statistics")
    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE, latest_data=latest,
                  warnings=warnings, skipped=reader.skipped, notes=notes, released=edition["released"], dataset=edition["dataset"],
                  edition_confirmed=edition["confirmed_current"], download_url=edition["table_url"] + "/download-source-dataset")


def queue(args: argparse.Namespace) -> Answer:
    rows, end, edition, warnings = read()
    block = section(rows, "undecided refugee family support category registrations and residence visa applications")
    head = [(col, same(str(text))) for col, text in in_order(rows[block[0]])]
    names = [text for _, text in head]
    if names != ["registrations", "registrations", "persons", "residence", "applications", "persons"]:
        raise Failure(6, f"source schema changed: the undecided table has the columns {', '.join(names)}")
    cols = [col for col, _ in head]
    records, reader = [], Reader()
    for stage, (label, cases, people) in (("registration, not yet decided", cols[:3]), ("residence visa application, not yet decided", cols[3:])):
        found = {}
        for n in block[1:]:
            tier = TIERS.get(same(str(rows[n].get(label, ""))))
            if tier is None:
                reader.skip(f"row {n}", f"unknown tier {rows[n].get(label)!r}")
                continue
            got = [reader.number(f"{stage}, {tier}, {what}", rows[n].get(col)) for what, col in (("cases", cases), ("people", people))]
            if None not in got:
                found[tier] = [value for value, _ in got]  # type: ignore[misc]
        for i in (0, 1):
            parts = [found.get(tier, [None, None])[i] for tier in TIERS.values()]
            if None not in parts and parts[0] + parts[1] != parts[2]:
                raise Failure(6, "source schema changed: Tier One and Tier Two do not add up to the total of undecided cases")
        records += [{"as_at": end.isoformat(), "stage": stage, "tier": tier, "cases": values[0], "people": values[1]}
                    for tier, values in found.items()]
    if not records:
        raise Failure(6, "source schema changed: no undecided cases could be read")
    return answer(records, lambda r: f"{r['stage']}, {r['tier']}: {show(r['cases'])} covering {show(r['people'])} people",
                  edition, warnings, reader, end, f"snapshot on {tablekit.long_date(end)}",
                  ["A count of undecided cases on one date. It is not a waiting time and says nothing about when a case will be decided."])


def activity(args: argparse.Namespace) -> Answer:
    rows, end, edition, warnings = read()
    records, reader, chosen = [], Reader(), None
    for step in ([args.step] if args.step else list(STEPS)):
        title, words, cases = STEPS[step]
        years: dict[str, int] = {}
        found: dict[tuple[str, int], dict[str, Any]] = {}
        tier, tiers = "", set()
        for n in section(rows, title):
            label = same(str(rows[n].get("A", "")))
            if label in TIERS:
                tier, years = TIERS[label], header(rows[n])
                tiers.add(tier)
                if not years:
                    raise Failure(6, f"source schema changed: {tier} has no header of years under {title!r}")
                chosen = chosen or choose_years(args, list(years.values()))
                continue
            what = {cases: "cases", "persons": "people"}.get(label)
            if what is None or not tier:
                reader.skip(f"row {n}", f"unknown row {rows[n].get('A')!r}")
                continue
            for col, year in years.items():
                if year in chosen:  # type: ignore[operator]
                    got = reader.number(f"{words}, {tier}, {what}, {year}", rows[n].get(col))
                    if got is not None:
                        found.setdefault((tier, year), {})[what] = got[0]
        if tiers != set(TIERS.values()):
            raise Failure(6, f"source schema changed: not every tier is there under {title!r}")
        records += [{"year_ended_june": year, "step": words, "tier": t, "case_type": cases,
                     **{k: found[(t, year)][k] for k in ("cases", "people") if k in found[(t, year)]}} for t, year in found
                    if args.tier is None or t == {"one": "Tier One", "two": "Tier Two", "both": "Both tiers"}[args.tier]]
    records.sort(key=lambda r: r["year_ended_june"])
    return answer(records, lambda r: f"{r['year_ended_june']}  {r['step']}, {r['tier']}: {show(r.get('cases'))} {r['case_type']}, {show(r.get('people'))} people",
                  edition, warnings, reader, end, f"year ended {tablekit.long_date(end)}",
                  ["Invitations and visas granted in a year are separate events, not the same families followed through."])


def arrivals(args: argparse.Namespace) -> Answer:
    rows, end, edition, warnings = read()
    block = section(rows, f"{CATEGORY} arrivals by nationality")
    years = header(rows[block[0]])
    names = [str(rows[n].get("A", "")).strip() for n in block[1:]]
    if not years or names[-1].casefold() != "total":
        raise Failure(6, "source schema changed: the arrivals table has no header of years or no Total row")
    chosen, reader, records, hidden = choose_years(args, list(years.values())), Reader(), [], 0
    wanted = pick(names, args.nationality, "nationality", {"DRC": "D.R. of Congo", "Burma": "Myanmar", "Türkiye": "Turkey"}) \
        if args.nationality is not None else None
    for n, name in zip(block[1:], names):
        for col, year in years.items():
            if year not in chosen or wanted is not None and name != wanted:
                continue
            got = reader.number(f"{name}, {year}", rows[n].get(col))
            if got is None:
                continue
            if got[0] is None and wanted is None:
                hidden += 1
                continue
            records.append({"year_ended_june": year, "nationality": name, "value": got[0], "unit": "people arrived",
                            **({"note": SUPPRESSED} if got[0] is None else {})})
    last = ("Other", "Total")
    records.sort(key=lambda r: (r["year_ended_june"], last.index(r["nationality"]) if r["nationality"] in last else -1,
                                -(r["value"] or 0), r["nationality"]))
    notes = ["Both tiers together. Nationalities with fewer than five in a year are counted under Other."]
    if hidden:
        notes.append(f"{hidden} nationality and year combination(s) are {SUPPRESSED}, and are not listed.")
    return answer(records, lambda r: f"{r['year_ended_june']}  {r['nationality']}: {show(r['value'])}" + (f" ({r['note']})" if r.get("note") else ""),
                  edition, warnings, reader, end, f"year ended {tablekit.long_date(end)}", notes)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("queue", help="undecided registrations and residence applications on the published date")
    two = sub.add_parser("activity", help="invitations to apply and residence visas granted, by tier and year")
    two.add_argument("--step", choices=tuple(STEPS), help="default: both")
    two.add_argument("--tier", choices=("one", "two", "both"), help="default: each tier and both together")
    add_years(two, "year ended June")
    three = sub.add_parser("arrivals", help="people who arrived, by nationality and year")
    three.add_argument("--nationality", help="one nationality as the source names it")
    add_years(three, "year ended June")
    for command, handler in ((one, queue), (two, activity), (three, arrivals)):
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=handler)
    return run(argv, parser, lambda args: args.handler(args), KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
