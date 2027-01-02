#!/usr/bin/env python3
"""Dated Residential Care Subsidy amounts from Work and Income's policy manual."""
from __future__ import annotations

import sys

import mapguide
import schedules
from kit import Parser, run

FOLDER = "https://map.workandincome.govt.nz/map/deskfile/extra-help-information/residential-care-subsidy-tables/"
INDEX = FOLDER + "index.html"
TABLES = {
    "asset-limits": ("asset-thresholds-current.html", "the most a single person or couple can own, with and without the house and car counted"),
    "income-exemptions": ("income-from-assets-exemption-current.html", "yearly income from assets that is not counted"),
    "allowances": ("personal-allowances-current-01.html", "weekly personal allowance and yearly clothing allowance a resident keeps"),
    "gifting": ("allowable-gifting-amounts-current.html", "yearly gifting limit, and the limit for gifts in recognition of care"),
}


def tables(args):
    return [{"table": k, "about": about, "url": FOLDER + page} for k, (page, about) in TABLES.items()], {}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("tables", help="the tables this skill reads")
    listing.set_defaults(answer=tables)
    getting = commands.add_parser("get", help="amounts that apply today, or applied on an earlier day")
    getting.add_argument("table", choices=[*TABLES, "all"])
    getting.add_argument("--on", metavar="YYYY-MM-DD", help="the table that applied on this day")
    getting.add_argument("--match", metavar="WORDS", help="only rows whose category holds all these words, such as single")
    getting.set_defaults(answer=lambda args: schedules.answer(args, TABLES, FOLDER, INDEX))
    past = commands.add_parser("history", help="every day a table changed")
    past.add_argument("table", choices=list(TABLES))
    past.set_defaults(answer=lambda args: schedules.dates(args, TABLES, FOLDER))
    for command in (listing, getting, past):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, lambda args: args.answer(args), schedules.show, source_url=INDEX,
               publisher=mapguide.PUBLISHER, licence=mapguide.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
