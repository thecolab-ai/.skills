#!/usr/bin/env python3
"""Dated Special Needs Grant and Civil Defence Payment maximums from Work and Income's policy manual."""
from __future__ import annotations

import sys

import mapguide
import schedules
from kit import Parser, run

FOLDER = "https://map.workandincome.govt.nz/map/deskfile/extra-help-information/special-needs-grant-tables/"
INDEX = FOLDER + "index.html"
TABLES = {
    "emergency": ("emergency-and-essential-needs-current-01.html",
                  "food, dental, bedding, medical, travel to treatment, ID, driver licence, water tank and other emergency needs"),
    "income-limits": ("income-limits-current.html", "weekly income limits before tax, by family type"),
    "asset-limits": ("asset-limits-current.html", "cash asset limits by family type, and the separate rule for food"),
    "stand-down": ("assistance-during-initial-stand-down-current-01.html", "help while waiting for a first benefit payment"),
    "re-establishment": ("re-establishment-grants-01.html",
                         "refugees, family violence, leaving hospital or prison, and leaving care"),
    "benefit-transfer": ("clients-transferring-between-benefits-01.html", "moving from a benefit to New Zealand Superannuation"),
    "rural": ("special-assistance-to-the-rural-sector-rates-curre-01.html", "special assistance to the rural sector"),
    "civil-defence": ("civil-defence-payment-rates-current-01.html",
                      "Civil Defence Payments: evacuee accommodation, lost livelihood, food, clothing and bedding"),
}


def tables(args):
    return [{"table": k, "about": about, "url": FOLDER + page} for k, (page, about) in TABLES.items()], {}


def get(args):
    results, meta = schedules.answer(args, TABLES, FOLDER, INDEX)
    if any(row["category"] == "Food" for r in results if r["table"] == "emergency" for g in r["groups"] for row in g["rows"]):
        meta["warnings"].append("Food has its own cash asset rule: see the conditions of the asset-limits table.")
    return results, meta


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("tables", help="the tables this skill reads")
    listing.set_defaults(answer=tables)
    getting = commands.add_parser("get", help="amounts that apply today, or applied on an earlier day")
    getting.add_argument("table", choices=[*TABLES, "all"])
    getting.add_argument("--on", metavar="YYYY-MM-DD", help="the table that applied on this day")
    getting.add_argument("--match", metavar="WORDS", help="only rows whose category holds all these words, such as food or dental")
    getting.set_defaults(answer=get)
    past = commands.add_parser("history", help="every day a table changed")
    past.add_argument("table", choices=list(TABLES))
    past.set_defaults(answer=lambda args: schedules.dates(args, TABLES, FOLDER))
    for command in (listing, getting, past):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, lambda args: args.answer(args), schedules.show, source_url=INDEX,
               publisher=mapguide.PUBLISHER, licence=mapguide.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
