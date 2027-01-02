#!/usr/bin/env python3
"""Refugee and protection claims made in New Zealand, decisions and the published approval rate."""
from __future__ import annotations

import argparse
import re
from datetime import datetime
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, pick, run, show, tidy, year_label

PUBLISHER = "Immigration New Zealand, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Migration - Refugee and Protection claims and decisions Year ended June 2016–2026",
         "table_url": "https://figure.nz/table/tFcbPdhfrCfVpfdN",
         "dataset": "Refugee and Protection Statistics Pack June 2026", "released": "2026-06"}
MEASURES = {"claims": "Claims", "decisions": "Decisions", "declined": "Declined (includes withdrawals)",
            "approved": "Approved", "approval rate": "Approval rate"}
SECTIONS = {"claims": r"refugee and protection claims by nationality",
            "approved": r"refugee and protection approvals by nationality",
            "overview": r"refugee and protection claims and decisions by financial year"}
SUPPRESSED = "not published: fewer than five, counted under Other"


def section(rows: dict[int, dict[str, Any]], title: str) -> tuple[dict[str, int], list[tuple[int, str, dict[str, Any]]]]:
    """({column: year}, [(row, label, cells)]) for one titled block, up to its Total or the next title."""
    order = sorted(rows)
    starts = [n for n in order if re.fullmatch(title, str(rows[n].get("A", "")).strip(), re.I)]
    # The contents list at the top repeats some titles; the block is the one followed by a header of years.
    for start in starts:
        after = [n for n in order if n > start]
        header = rows[after[0]] if after else {}
        years = {col: year_label(value) for col, value in in_order(header) if col != "A"}
        if len(years) < 2 or None in years.values():
            continue
        body = []
        for n in after[1:]:
            label = str(rows[n].get("A", "")).strip()
            if n - (body[-1][0] if body else after[0]) > 1 or label.startswith("*"):
                break
            body.append((n, label, rows[n]))
            if label.casefold() == "total":
                break
        if body:
            return years, body  # type: ignore[return-value]
    raise Failure(6, f"source schema changed: no table titled like {title!r}")


def data_end(rows: dict[int, dict[str, Any]], last_year: int):
    for n in sorted(rows)[:15]:
        found = re.search(r"current to (\d{1,2} \w+ \d{4})", str(rows[n].get("A", "")), re.I)
        if found:
            try:
                end = datetime.strptime(found[1], "%d %B %Y").date()
            except ValueError:
                break
            if end.year == last_year and end.month == 6:
                return end
            break
    raise Failure(6, "source schema changed: the pack's 'Current to' date is missing or does not fit its last year")


def read() -> tuple[dict[int, dict[str, Any]], dict[str, Any], list[str]]:
    edition, warnings = tablekit.figure_edition(
        "refugee and protection claims",
        r"Migration - Refugee and Protection claims and decisions Year ended June \d{4}[–-]\d{4}",
        "Immigration New Zealand", KNOWN)
    return tablekit.figure_workbook(edition).sheet(r"sheet1"), edition, warnings


def answer(records, line, rows, edition, warnings, reader, last_year, notes) -> Answer:
    end = data_end(rows, last_year)
    warnings = warnings + tablekit.overdue(end, 455, "www.immigration.govt.nz/about-us/research-and-statistics/statistics")
    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"year ended {tablekit.long_date(end)}", warnings=warnings, skipped=reader.skipped, notes=notes,
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def claims(args: argparse.Namespace) -> Answer:
    rows, edition, warnings = read()
    years, body = section(rows, SECTIONS["overview"])
    chosen, reader, records, seen = choose_years(args, list(years.values())), Reader(), [], set()
    for n, label, cells in body:
        key = label.rstrip("* ").casefold()
        if key not in MEASURES:
            reader.skip(f"row {n}", f"unknown measure {label!r}")
            continue
        seen.add(key)
        for col, year in years.items():
            if year not in chosen:
                continue
            got = reader.number(f"{label}, {year}", cells.get(col))
            if got is None:
                continue
            value, note = got
            rate = key == "approval rate"
            if rate and value is not None:
                if not 0 <= value <= 1:
                    reader.skip(f"{label}, {year}", f"not a share between 0 and 1: {value}")
                    continue
                value = tidy(value * 100)
            records.append({"year_ended_june": year, "measure": MEASURES[key], "value": value,
                            "unit": "percent of decisions" if rate else "claims", **({"note": note} if note else {})})
    if not {"claims", "decisions", "approved"} <= seen:
        raise Failure(6, "source schema changed: the overview table has lost its claims, decisions or approvals row")
    order = list(MEASURES.values())
    records.sort(key=lambda r: (r["year_ended_june"], order.index(r["measure"])))
    return answer(records, lambda r: f"{r['year_ended_june']}  {r['measure']}: {show(r['value'])} {r['unit']}",
                  rows, edition, warnings, reader, max(years.values()),
                  ["The approval rate is Immigration New Zealand's published share of decisions made in the year, not of claims made in it."])


def nationality(args: argparse.Namespace) -> Answer:
    rows, edition, warnings = read()
    years, body = section(rows, SECTIONS[args.kind])
    chosen, reader, records = choose_years(args, list(years.values())), Reader(), []
    if body[-1][1].casefold() != "total":
        raise Failure(6, "source schema changed: the nationality table has no Total row")
    listed, wanted = [label for _, label, _ in body], None
    if args.nationality is not None:
        # A nationality that only the pack's other table lists never reached five here: that is an answer, not a wrong name.
        try:
            others = [label for _, label, _ in section(rows, SECTIONS["approved" if args.kind == "claims" else "claims"])[1]]
        except Failure:
            others = []
        wanted = pick(listed + others, args.nationality, "nationality",
                      {"DRC": "D.R. of Congo", "Burma": "Myanmar", "Türkiye": "Turkey"})
        if wanted not in listed:
            body = [(0, wanted, {})]
    unit, hidden = "claims" if args.kind == "claims" else "claims approved", 0
    for n, label, cells in body:
        if wanted is not None and label != wanted:
            continue
        for col, year in years.items():
            if year not in chosen:
                continue
            got = reader.number(f"{label}, {year}", cells.get(col))
            if got is None:
                continue
            value = got[0]
            if value is None and wanted is None:
                hidden += 1
                continue
            records.append({"year_ended_june": year, "nationality": label, "value": value, "unit": unit,
                            **({"note": SUPPRESSED} if value is None else {})})
    last = ("Other", "Total")
    records.sort(key=lambda r: (r["year_ended_june"], last.index(r["nationality"]) if r["nationality"] in last else -1,
                                -(r["value"] or 0), r["nationality"]))
    notes = ["Nationalities with fewer than five in a year are counted under Other."]
    if hidden:
        notes.append(f"{hidden} nationality and year combination(s) are {SUPPRESSED}, and are not listed.")
    return answer(records, lambda r: f"{r['year_ended_june']}  {r['nationality']}: {show(r['value'])} {r['unit']}"
                  + (f" ({r['note']})" if r.get("note") else ""), rows, edition, warnings, reader, max(years.values()), notes)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("claims", help="claims, decisions, declined, approved and the published approval rate")
    add_years(one, "year ended June")
    one.set_defaults(handler=claims)
    two = sub.add_parser("nationality", help="claims or approvals by nationality")
    two.add_argument("--kind", choices=("claims", "approved"), default="claims")
    two.add_argument("--nationality", help="one nationality as the source names it")
    add_years(two, "year ended June")
    two.set_defaults(handler=nationality)
    for command in (one, two):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, lambda args: args.handler(args), KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
