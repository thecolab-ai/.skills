#!/usr/bin/env python3
"""Canonical Python CLI for napier-cruise-ships."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://www.napierport.co.nz/quick-links/cruise-schedule/"
PUBLISHER = "Napier Port"
LICENCE = "© Napier Port. Informational, non-commercial use only. Prominent acknowledgement required."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HEADER = "BERTH ETA ETD TIME VESSEL AGENT OPERATOR STAR RATING FROM TO PASS CREW"
TERMS = "https://www.napierport.co.nz/port-of-napier-ltd-website-terms-of-use/"


class Calls(HTMLParser):
    """Read only outer cells. Nested visit details contain a different arrival time."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.rows = []
        self.cell = []

    def handle_starttag(self, tag, attrs):
        if tag != "div":
            return
        cls = dict(attrs).get("class")
        if self.depth == 0:
            if cls != f"row row-{len(self.rows) + 1}":
                raise ValueError("unexpected cruise row or gap")
            self.rows.append([])
        elif self.depth == 1:
            if cls != f"cell cell-{len(self.rows[-1]) + 1}":
                raise ValueError("changed cruise column order")
            self.cell = []
        self.depth += 1

    def handle_data(self, data):
        if self.depth == 2:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "div":
            if self.depth == 2:
                self.rows[-1].append(" ".join(" ".join(self.cell).split()))
            self.depth -= 1


def call(row):
    berth, eta, day, time, vessel, _, operator, _, origin, dest, passengers, crew = row
    if not vessel or not berth or any(v and not v.isdecimal() for v in (passengers, crew)):
        raise ValueError("missing vessel, berth or unexpected passenger/crew count")
    departure = datetime.strptime(day + " " + time, "%a %d-%b-%Y %H.%M")
    label, clock = eta.split(" | ")
    if day != departure.strftime("%a %d-%b-%Y") or label != day[:-5]:
        raise ValueError("ETA year unknown or inconsistent port dates")
    ready = datetime.strptime(day + " " + clock, "%a %d-%b-%Y %H:%M")
    if ready >= departure:
        raise ValueError("disembarkation time conflicts with departure")
    return {"vessel": vessel, "berth": berth, "disembarkation_eta": ready.isoformat(timespec="minutes"),
            "etd": departure.isoformat(timespec="minutes"), "operator": operator or None,
            "from": origin or None, "to": dest or None, "passengers": int(passengers) if passengers else None,
            "crew": int(crew) if crew else None}


def parse(page):
    start = '<div class="divtable-head clear">'
    if (page.count(start) != 1 or "</html>" not in page or 'rel="next"' in page
            or "passengers being ready to disembark" not in page):
        raise ValueError("missing, paged or changed Napier cruise schedule")
    header, _, body = page.partition(start)[2].partition('<div class="divtable-body asd tablefortabs clear">')
    table, end, _ = body.partition('<div class="not-data"')
    if not end or " ".join(re.sub("<[^>]+>", " ", header).split()) != HEADER or 'pagination' in body:
        raise ValueError("incomplete or changed cruise table")
    parser = Calls()
    parser.feed(table)
    parser.close()
    if parser.depth or not parser.rows or len(parser.rows) != page.count('class="visitdetailslink"'):
        raise ValueError("empty or incomplete cruise schedule")
    calls = [call(row) for row in parser.rows]
    if len({(c["vessel"], c["disembarkation_eta"]) for c in calls}) != len(calls):
        raise ValueError("duplicate vessel call")
    if max(c["etd"][:10] for c in calls) < datetime.now(NZ).date().isoformat():
        raise ValueError("only past cruise dates published")
    return calls


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Napier Port cruise calls", allow_abbrev=False)
    parser.add_argument("--date", help="listed passenger ETA date, YYYY-MM-DD")
    parser.add_argument("--vessel", help="case-insensitive part of a ship name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                if datetime.strptime(args.date, "%Y-%m-%d").date().isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise InputError("expected date YYYY-MM-DD") from None
        if args.vessel is not None and not args.vessel.strip():
            raise InputError("empty vessel name")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.napierport.co.nz"}, timeout=12)
        calls = parse(page)
        matches = [c for c in calls if (not args.date or c["disembarkation_eta"][:10] == args.date)
                   and (not args.vessel or args.vessel.strip().casefold() in c["vessel"].casefold())]
        if not matches:
            raise InputError(f"No match among {len(calls)} listed calls. Unlisted calls unknown.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(terms_url=TERMS, total=len(calls), returned=len(matches), paging_complete=True,
                    page_updated=None, time_zone="Pacific/Auckland (assumed port local)",
                    note="ETA is when passengers are expected to be ready to disembark. "
                         "Schedule may change. Update time unknown. Counts are listed figures only.")
        data = result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(LICENCE, TERMS)
        print(f"{len(matches)} of {len(calls)} listed calls | {meta['time_zone']} | {meta['note']}")
        for c in matches:
            print(f"{c['vessel']} | berth {c['berth']} | ETA {c['disembarkation_eta']} | ETD {c['etd']} | "
                  f"{c['from'] or 'unknown'} to {c['to'] or 'unknown'} | "
                  f"passengers {c['passengers'] if c['passengers'] is not None else 'unknown'} | "
                  f"crew {c['crew'] if c['crew'] is not None else 'unknown'}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
