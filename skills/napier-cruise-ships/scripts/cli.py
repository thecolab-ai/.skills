#!/usr/bin/env python3
"""Canonical Python CLI for napier-cruise-ships."""
from __future__ import annotations

import html
import unicodedata
import argparse
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://www.napierport.co.nz/quick-links/cruise-schedule/"
PUBLISHER = "Napier Port"
LICENCE = "© Napier Port. Informational, non-commercial use only. Prominent acknowledgement required."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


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


def number(value):
    if value and re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value):
        return int(value.replace(",", ""))
    return None


def call(row):
    berth, eta, day, time, vessel, _, operator, _, origin, dest, passengers, crew = (
        None if not v or v.casefold() == "to be notified" else v for v in row)
    if not all((vessel, eta, day, time)):
        raise ValueError("missing vessel or schedule date")
    departure = datetime.strptime(day + " " + time, "%a %d-%b-%Y %H.%M")
    label, clock = eta.split(" | ")
    # The ETA omits its year. Use the most recent matching month/day on or before ETD.
    month_day = datetime.strptime(label + "-2000", "%a %d-%b-%Y")
    year = departure.year - ((month_day.month, month_day.day) > (departure.month, departure.day))
    ready = datetime.strptime(f"{label}-{year} {clock}", "%a %d-%b-%Y %H:%M")
    if day != departure.strftime("%a %d-%b-%Y") or label != ready.strftime("%a %d-%b"):
        raise ValueError("inconsistent port dates")
    if ready >= departure:
        raise ValueError("disembarkation time conflicts with departure")
    return {"vessel": vessel, "berth": berth, "disembarkation_eta": ready.isoformat(timespec="minutes"),
            "etd": departure.isoformat(timespec="minutes"), "operator": operator or None,
            "from": origin or None, "to": dest or None, "passengers": number(passengers),
            "crew": number(crew)}


def parse(page):
    start = '<div class="divtable-head clear">'
    if (page.count(start) != 1 or "</html>" not in page
            or "passengers being ready to disembark" not in page):
        raise ValueError("missing, paged or changed Napier cruise schedule")
    # The publisher leaves this outer wrapper open at the end of the body.
    if "<div#page> not closed before </body> in <body>" in empty_page.read(page).faults:
        page = page.replace("</body>", "</div></body>", 1)
    empty_page.whole_list(page)
    header, opening, body = page.partition(start)[2].partition('<div class="divtable-body asd tablefortabs clear">')
    table, end, _ = body.partition('<div class="not-data"')
    if not end or " ".join(re.sub("<[^>]+>", " ", header).split()) != HEADER or 'pagination' in body:
        raise ValueError("incomplete or changed cruise table")
    parser = Calls()
    parser.feed(table)
    parser.close()
    if parser.depth or len(parser.rows) != page.count('class="visitdetailslink"'):
        raise ValueError("empty or incomplete cruise schedule")
    if not parser.rows:
        # The "No Data Found" box is always in the page, hidden unless the list is empty.
        box = re.match(r'[^<]*<div class="not-data"[^>]*>[^<]*</div>\s*</div>', body)
        if not box:
            raise ValueError("unexpected content in the empty cruise table")
        empty_page.check(page, region="div.not-data", notice="No Data Found")
    groups, skipped = {}, []
    for index, row in enumerate(parser.rows, 1):
        try:
            record = call(row)
        except ValueError:
            skipped.append(index)
            continue
        key = record["vessel"].casefold(), record["disembarkation_eta"]
        groups.setdefault(key, []).append((index, record))
    calls = []
    for group in groups.values():
        first = group[0][1]
        if all(record == first for _, record in group):
            calls.append(first)
            group = group[1:]
        skipped.extend(index for index, _ in group)
    skipped.sort()
    if parser.rows and not calls:
        raise ValueError(f"No unambiguous readable cruise calls. Skipped rows {skipped}.")
    if calls and max(c["etd"][:10] for c in calls) < datetime.now(NZ).date().isoformat():
        raise ValueError("only past cruise dates published")
    return calls, skipped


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
        if args.vessel is not None and not plain(args.vessel):
            raise InputError("empty vessel name")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.napierport.co.nz"}, timeout=12, same_page=True)
        calls, skipped = parse(page)
        total = len(calls) + len(skipped)
        warning = f"Skipped {len(skipped)} unreadable, duplicate or conflicting call rows {skipped}. Coverage partial. " if skipped else ""
        matches = [c for c in calls if (not args.date or c["disembarkation_eta"][:10] == args.date)
                   and (not args.vessel or plain(args.vessel) in plain(c["vessel"]))]
        if calls and not matches and skipped:
            raise ValueError(warning + "No match among the readable calls.")
        if calls and not matches:
            raise InputError(f"No match among {len(calls)} readable calls. Unlisted calls unknown.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(terms_url=TERMS, total=total, partial=bool(skipped), returned=len(matches), paging_complete=True,
                    page_updated=None, time_zone="Pacific/Auckland (assumed port local)",
                    note=warning + "ETA is when passengers are expected to be ready to disembark. "
                         "Schedule may change. Update time unknown. Counts are listed figures only.")
        if not calls:
            meta["note"] += " No cruise calls listed. Check with the port for current schedules."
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
        print(f"{len(matches)} of {total} listed calls | {meta['time_zone']} | {meta['note']}")
        for c in matches:
            print(f"{c['vessel']} | berth {c['berth'] or 'unknown'} | ETA {c['disembarkation_eta']} | ETD {c['etd']} | "
                  f"{c['from'] or 'unknown'} to {c['to'] or 'unknown'} | "
                  f"passengers {c['passengers'] if c['passengers'] is not None else 'unknown'} | "
                  f"crew {c['crew'] if c['crew'] is not None else 'unknown'}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
