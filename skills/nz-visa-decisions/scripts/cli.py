#!/usr/bin/env python3
"""New Zealand visa applications approved and declined, by nationality and visa category."""
from __future__ import annotations

import argparse
import sys

import figurenz
from figurenz import Dim, Table
from tablekit import InputError

PUBLISHER = "Immigration New Zealand, republished by Figure.NZ"
NOTES = ["Counts of applications decided, not of people. One person can apply more than once, and one application can cover a family.",
         "Immigration New Zealand randomly rounds every count to a multiple of 3, so a 0 can be a very small number, and parts do "
         "not add up exactly. It prints no total for these breakdowns."]
NATIONALITY = Dim("nationality", "Nationality", "Nationality Code", help="country name as published, or all",
                  aliases={"Great Britain": "UK", "Britain": "UK", "US": "USA", "United States": "USA", "America": "USA",
                           "Korea": "South Korea"})
SUBSTREAM = Dim("substream", "Visa application substream", loose=True, help="visa category, such as Fee Paying, or all")
STREAM = Dim("stream", "Visa application stream", loose=True, help="residence only: Business / Skilled, Family, or International / Humanitarian")
CRITERIA = Dim("criteria", "Application criteria", loose=True, help="work only: the exact visa type, such as Accredited Employer, or all")
DECISION = Dim("decision", "Decision outcome", loose=True, help="approved or declined")


def table(slug: str, title: str, dims: list[Dim], rows: int) -> Table:
    return Table(search="visa", title=rf"Migration - {title},? \d{{4}}\D\d{{4}}", slug=slug, provider="Immigration New Zealand",
                 year="Year", dims=[*dims, DECISION], period=lambda year: f"year ended December {year}", due=15,
                 min_rows=rows, notes=NOTES, max_bytes=8_000_000)


# Each breakdown is a table of its own. The question decides which one is read.
TABLES = {
    "student/nationality": table("AbXsa5O2L8PtY53s", "Student visa applications by nationality", [NATIONALITY], 2000),
    "student/substream": table("Nf1vCCxCQRi31kNp", "Student visa applications by decision and visa substream", [SUBSTREAM], 80),
    "student/nationality+substream": table("5KbjuLDYasVXr29e", "Student visa applications by nationality and visa substream", [SUBSTREAM, NATIONALITY], 5000),
    "work/nationality": table("S1Zd9JdW5H1XF6K8", "Work visa applications, by decision and nationality", [NATIONALITY], 2000),
    "work/substream": table("WfunPSdC9w0jOeKq", "Work visa applications, by decision and visa substream", [SUBSTREAM], 150),
    "work/nationality+substream": table("0skldhncwjEiLuU9", "Work visa applications, by decision, visa substream and nationality", [SUBSTREAM, NATIONALITY], 9000),
    "work/criteria": table("eizPCMQqpM4h6lMr", "Work visa applications, by decision, visa substream and criteria", [SUBSTREAM, CRITERIA], 1000),
    "residence/nationality": table("Cr10C2Ut2VlAJWdS", "Residence visa applications, by decision, and nationality", [NATIONALITY], 2000),
    "residence/substream": table("17TvcVe3y4byMvUB", "Residence visa applications, by decision, application stream, and application substream", [STREAM, SUBSTREAM], 200),
    "residence/nationality+stream": table("Mr5ttCwFkw4kyUdw", "Residence visa applications, by decision, application stream and nationality", [STREAM, NATIONALITY], 3500),
}


def route(args: argparse.Namespace) -> str:
    """The published table that has the breakdowns in the question."""
    if args.command == "options":
        asked = {args.of} if args.of else {"substream"}
    else:
        asked = {name for name in ("nationality", "substream", "stream", "criteria") if getattr(args, name) is not None}
    if "stream" in asked and args.visa != "residence":
        raise InputError("--stream is for residence visas only. Work and student visas have --substream")
    if "criteria" in asked:
        if args.visa != "work" or "nationality" in asked:
            raise InputError("--criteria is published for work visas only, and not by nationality")
        return "work/criteria"
    if "nationality" in asked and len(asked) > 1:
        if args.visa == "residence" and "substream" in asked:
            raise InputError("residence decisions are published by nationality and --stream, not by nationality and --substream")
        return args.visa + ("/nationality+stream" if args.visa == "residence" else "/nationality+substream")
    return f"{args.visa}/nationality" if asked == {"nationality"} else f"{args.visa}/substream"


def extra(parser: argparse.ArgumentParser, command: str) -> None:
    parser.add_argument("--visa", required=True, choices=["work", "student", "residence"], help="kind of visa")
    if command == "options":
        parser.add_argument("--of", choices=["nationality", "substream", "stream", "criteria"], help="which labels to list (default substream)")


def main(argv: list[str] | None = None) -> int:
    return figurenz.main(sys.argv[1:] if argv is None else argv, tables=TABLES, publisher=PUBLISHER, route=route, extra=extra,
                         about="New Zealand visa applications approved and declined, by year, nationality and visa category.")


if __name__ == "__main__":
    raise SystemExit(main())
