#!/usr/bin/env python3
"""Read teacher aide rates from the 2026–28 NZ Support Staff in Schools agreement."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

HOST = "web-assets.education.govt.nz"
URL = "https://web-assets.education.govt.nz/s3fs-public/2026-06/Support%20Staff%20in%20Schools%27%20Collective%20Agreement%202026-2028_0.pdf?VersionId=s6eMkn9ZMwitGGJPs9nXMYBKIy3zJS2H"
INDEX = "https://www.education.govt.nz/education-professionals/schools-year-0-13/people-and-employment/support-staff-schools-collective-and-individual-employment-agreements"
OWNER = "Ministry of Education"
CREDIT = "Crown copyright © Ministry of Education. CC BY-NC 4.0. Table extracted and reformatted."
EDITION = "a40d0e84e54f7ff5218cc11afcb587eab969b8e9a0ffcdec1a84aa77eb4ea26c"
START, END = "2026-03-24", "2028-06-23"
DATES = ("2023-12-01", "2026-03-24", "2027-03-23")
GRADES = {"A": 2, "B-C": 10, "D": 6}
NOTE = ("Printed hourly rates in clause 3A.4.3 only. Dates are NZ calendar dates. "
        "First column is historical. Check for later agreements. Pay can differ. "
        "Placement, progression, allowances and individual entitlement unknown.")
HEAD = "Work Matrix Grade Step "
TAIL = " Hourly rates effective 24 March 2026 Hourly rates effective 23 March 2027 "
CLAUSE = "3A.4.3 Teacher Aide Pay Rates " + HEAD + "Hourly rates effective 1 December 2023" + TAIL
SETTLEMENT = ("2. Pay rates for Teacher Aides The parties agree that the pay rates for teacher aides "
              "are as shown below: " + HEAD + "Printed rates in the SSSCA 2022-2024" + TAIL)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def page_text(pdf, number):
    # Only for the two inspected Flate streams in this exact edition.
    marker = rb"\r%d 0 obj\r<</Filter/FlateDecode/Length (\d+)>>stream\r\n" % number
    match, = re.finditer(marker, pdf)
    end = match.end() + int(match[1])
    if not pdf.startswith(b"\r\nendstream\rendobj", end):
        raise ValueError("Incomplete pay table")
    stream = zlib.decompress(pdf[match.end():end])
    # Each table uses unescaped ASCII literal strings split across text runs.
    fragments = re.findall(rb"\(([^()]*)\)", stream)
    return " ".join(b"".join(fragments).decode("latin1").split())


def schedule(pdf):
    if hashlib.sha256(pdf).hexdigest() != EDITION:
        raise ValueError("Cannot verify the published PDF edition. Check the Ministry agreement page.")
    clause = page_text(pdf, 52)
    settlement = page_text(pdf, 153)
    _, body = clause.split(CLAUSE)
    table, _ = body.split(" Notes:")
    _, copy = settlement.split(SETTLEMENT)
    if table != copy:
        raise ValueError("Pages 23 and 71 disagree")
    tokens = table.split()
    rows = []
    for grade, count in GRADES.items():
        if not tokens or tokens.pop(0) != grade:
            raise ValueError("Unexpected grade")
        for step in range(1, count + 1):
            if len(tokens) < 4 or tokens.pop(0) != str(step):
                raise ValueError("Missing or repeated step")
            values, tokens = tokens[:3], tokens[3:]
            if not all(re.fullmatch(r"\$[1-9]\d\.\d{2}", v) for v in values):
                raise ValueError("Unrecognised hourly rate")
            rows.append(dict(grade=grade, step=step, hourly_nzd=dict(zip(DATES, values))))
    if tokens:
        raise ValueError("Unexpected additional rates")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--grade", type=str.upper, choices=GRADES)
    parser.add_argument("--step", type=int, help="Step within the selected grade")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.step is not None and (not args.grade or not 1 <= args.step <= GRADES[args.grade]):
            raise ValueError("Give --grade and a step within it. A 1–2, B-C 1–10, D 1–6.")
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    try:
        pdf, _, _ = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=20, max_bytes=1500000, same_page=True)
        rows = schedule(pdf)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, zlib.error) as exc:
        return error_envelope(6, str(exc) + " " + INDEX, provenance(URL, OWNER))
    matches = [r for r in rows if (not args.grade or r["grade"] == args.grade)
               and (args.step is None or r["step"] == args.step)]
    today = datetime.now(NZ).date().isoformat()
    meta = provenance(URL, OWNER, licence=CREDIT)
    meta.update(agreement_start=START, agreement_end=END, ministry_page=INDEX, pages=[23, 71],
                total=len(rows), returned=len(matches), paging_complete=True, partial=False,
                notice=NOTE + (" Outside the stated agreement period." if not START <= today <= END else ""))
    return result_envelope(matches, meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT)
        print("Support Staff in Schools’ Collective Agreement", START, "to", END, "| pp. 23 and 71")
        print(m["notice"])
        print(m["returned"], "of", m["total"], "steps. NZD per hour, effective dates below.")
        print("Grade", "Step", *DATES, sep=" | ")
        for row in data["results"]:
            print(row["grade"], row["step"], *row["hourly_nzd"].values(), sep=" | ")
        print(URL, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
