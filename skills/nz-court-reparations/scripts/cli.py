#!/usr/bin/env python3
"""Court-ordered reparation and fines owed and collected in New Zealand. National totals only."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, run, same, tidy, year_label

PUBLISHER = "Ministry of Justice, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Justice - Collections Unit closing outstanding balance, impositions, receipts, arrangements and reparations 2016–2025",
         "table_url": "https://figure.nz/table/uqFp2mNxDIk8sPAs",
         "dataset": "Justice Statistics: Collections 2025", "released": "2025-09-16"}
MINISTRY = "www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/"
FLOW, BALANCE = "during the year", "balance"
# command: {row name in the source: (words, kind)}
MEASURES = {
    "reparation": {"reparation outstanding": ("Reparation still owed", BALANCE), "reparation receipts": ("Reparation received", FLOW)},
    "collections": {"impositions": ("Fines, fees and reparation newly imposed", FLOW), "receipts": ("Fines, fees and reparation received", FLOW),
                    "under arrangement": ("Owed and under a payment arrangement", BALANCE),
                    "closing outstanding balance": ("Fines, fees and reparation still owed", BALANCE)},
}


def amounts(args: argparse.Namespace) -> Answer:
    edition, warnings = tablekit.figure_edition(
        "reparation", r"Justice - Collections Unit closing outstanding balance, impositions, receipts, arrangements and reparations \d{4}[–-]\d{4}",
        "Ministry of Justice", KNOWN)
    rows = tablekit.figure_workbook(edition).sheet(r"1\..*outstanding balance")
    text = " ".join(str(cells.get("A", "")) for cells in rows.values())
    dated = re.search(r"As at 30 June (20\d\d), the closing outstanding balance .{0,40}?was \$([\d.]+) million", text)
    top, years = next(((n, found) for n in sorted(rows)
                       if len(found := {col: year_label(value) for col, value in in_order(rows[n]) if col != "A" and year_label(value)}) > 1),
                      (0, {}))
    measures = MEASURES[args.command]
    named = {same(str(cells.get("A", ""))): cells for n, cells in rows.items() if n > top}
    missing = [name for table in MEASURES.values() for name in table if name not in named]
    if not years or missing:
        raise Failure(6, f"source schema changed: the table has no {', '.join(missing) or 'header of years'}")
    last = max(years.values())
    # The sheet states one balance in words. It settles the unit (dollars) and the date (30 June).
    newest = named["closing outstanding balance"].get(next(col for col, year in years.items() if year == last))
    if not dated:
        warnings.append("The sheet no longer states its closing balance in words, so the unit (dollars) and the date (30 June) could not be confirmed.")
    elif int(dated[1]) != last or not isinstance(newest, float) or abs(newest / 1e6 - float(dated[2])) > 0.06:
        raise Failure(6, "source schema changed: the closing balance does not match the amount and date the sheet gives in words")
    chosen, reader, records = choose_years(args, list(years.values())), Reader(), []
    for col, year in years.items():
        for name, (words, kind) in measures.items():
            got = reader.number(f"{words}, {year}", named[name].get(col)) if year in chosen else None
            if got is None:
                continue
            value, note = got
            records.append({"year_ended_june": year, "measure": words, "kind": kind,
                            **({"as_at": f"{year}-06-30"} if kind == BALANCE else {}),
                            "value": None if value is None else tidy(round(value, 2)), "unit": "NZD", **({"note": note} if note else {})})
    end = date(last, 6, 30)
    if edition["released"] != KNOWN["released"]:
        warnings += tablekit.overdue(end, 455, MINISTRY)
    else:
        warnings.append("These figures end at June 2025. The Ministry of Justice published figures to June 2026 on 15 September 2026. "
                        f"They are not in this answer: open them at {MINISTRY}")

    def line(r: dict[str, Any]) -> str:
        when = f"on 30 June {r['year_ended_june']}" if r["kind"] == BALANCE else f"in the year ended June {r['year_ended_june']}"
        return f"{r['measure']} {when}: " + ("not published" if r["value"] is None else f"${r['value']:,.2f}")

    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"year ended {tablekit.long_date(end)}", warnings=warnings, skipped=reader.skipped,
                  notes=["The amounts do not add up to the closing balance. The Ministry says it also holds pending arrangements, appeals, reviews and "
                         "fines under enforcement.",
                         "Reparation is included in the figures for all collections."],
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, words in (("reparation", "reparation still owed and received"), ("collections", "all fines, fees and reparation handled by the Collections Unit")):
        command = sub.add_parser(name, help=words)
        add_years(command, "year ended June")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, amounts, KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
