#!/usr/bin/env python3
"""Final Australian House two-candidate preferred results, 2025."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://results.aec.gov.au/31496/Website/Downloads/HouseTcpByCandidateByVoteTypeDownload-31496.csv"
PUBLISHER = "Australian Electoral Commission"
LICENCE = "CC BY 4.0, © Commonwealth of Australia 2017"
SEATS = {"ACT": 3, "NSW": 46, "NT": 2, "QLD": 30, "SA": 10, "TAS": 5, "VIC": 38, "WA": 16}
HEADER = ("StateAb,DivisionID,DivisionNm,CandidateID,Surname,GivenNm,BallotPosition,Elected,"
          "HistoricElected,PartyAb,PartyNm,OrdinaryVotes,AbsentVotes,ProvisionalVotes,"
          "PrePollVotes,PostalVotes,TotalVotes,Swing")
VOTE_TYPES = ("ordinary", "absent", "provisional", "pre_poll", "postal")


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_results(text):
    stream = io.StringIO(text)
    stamp = re.fullmatch(
        r"2025 Federal Election House of Representatives Two Candidate Preferred By Candidate By Vote Type "
        r"\[Event:31496 Phase:FinalResults Generated:(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d) .+\]",
        stream.readline().strip(),
    )
    if not stamp or stream.readline().strip() != HEADER:
        raise ValueError("Expected AEC 2025 final House TCP file and column headings")
    generated = stamp[1]
    if datetime.fromisoformat(generated) < datetime(2025, 6, 16, 10, 38, 41):
        raise ValueError("File predates the verified final results")

    divisions = {}
    candidate_ids = set()
    for line, row in enumerate(csv.reader(stream, strict=True), 3):
        if len(row) != 18 or not all(field.strip() for field in row):
            raise ValueError(f"Incomplete candidate on line {line}")
        state, division_id, name, candidate_id, surname, given, _, elected = row[:8]
        if (state not in SEATS or elected not in ("Y", "N") or candidate_id in candidate_ids
                or not all(value.isdecimal() for value in [division_id, candidate_id, *row[11:17]])):
            raise ValueError(f"Invalid candidate or votes on line {line}")
        candidate_ids.add(candidate_id)
        votes = dict(zip(VOTE_TYPES, map(int, row[11:16])))
        total = int(row[16])
        if total != sum(votes.values()) or total == 0:
            raise ValueError(f"Inconsistent TCP votes for {name}")
        seat = divisions.setdefault(division_id, {
            "division": name, "state": state, "division_id": division_id, "candidates": [],
        })
        if (state, name) != (seat["state"], seat["division"]):
            raise ValueError("Conflicting division details")
        seat["candidates"].append({
            "given_name": given, "surname": surname, "party": row[10], "party_code": row[9],
            "elected": elected == "Y", "tcp_votes": total, "votes_by_type": votes,
        })

    seats = list(divisions.values())
    if (Counter(s["state"] for s in seats) != SEATS
            or len({s["division"].casefold() for s in seats}) != len(seats)):
        raise ValueError("Expected all 150 distinct divisions across eight jurisdictions")
    for seat in seats:
        pair = seat["candidates"]
        pair.sort(key=lambda c: c["tcp_votes"], reverse=True)
        if len(pair) != 2 or [c["elected"] for c in pair] != [True, False] or pair[0]["tcp_votes"] == pair[1]["tcp_votes"]:
            raise ValueError(f"Expected two finalists and one consistent winner in {seat['division']}")
    return generated, seats


def run(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    results = parser.add_subparsers(required=True).add_parser("results", allow_abbrev=False)
    filters = results.add_mutually_exclusive_group()
    filters.add_argument("--division", help="exact 2025 electorate name, case insensitive")
    filters.add_argument("--state", type=str.upper, choices=SEATS)
    results.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    body, _, _ = nzfetch.fetch_bytes(SOURCE_URL, allowed_hosts={"results.aec.gov.au"},
                                     timeout=10, max_bytes=200_000)
    generated, seats = parse_results(body.decode("utf-8-sig"))
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=generated)
    meta.update(election="2025 Australian federal election, House TCP (final)",
                generated_timezone="unspecified", total_divisions=len(seats), complete=True)
    if args.division is not None:
        seats = [s for s in seats if s["division"].casefold() == args.division.strip().casefold()]
        if not seats:
            raise InputError("Unknown 2025 House division. Run results without filters to list all.")
    if args.state:
        seats = [s for s in seats if s["state"] == args.state]
    meta["matched_divisions"] = len(seats)
    return result_envelope(seats, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (InputError, nzfetch.FetchError, ValueError, csv.Error) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, str(exc), provenance(SOURCE_URL, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['election']} | {meta['matched_divisions']} of {meta['total_divisions']} divisions (complete file)")
        for seat in payload["results"]:
            print(f"{seat['division']} ({seat['state']})")
            for c in seat["candidates"]:
                detail = ", ".join(f"{key} {v:,}" for key, v in c["votes_by_type"].items())
                marker = " elected" if c["elected"] else ""
                print(f"  {c['given_name']} {c['surname']} ({c['party']}) {c['tcp_votes']:,} votes{marker} ({detail})")
        print(f"{PUBLISHER} | {LICENCE} | {SOURCE_URL}")
        print(f"Generated {meta['latest_data']} (zone unspecified), retrieved {meta['retrieved_at']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
