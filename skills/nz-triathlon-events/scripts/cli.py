#!/usr/bin/env python3
"""Read Triathlon New Zealand event listings, including multi-day races."""
import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

PAGE = "https://www.triathlon.kiwi/events-calendar"
EXPORT = "https://docs.google.com/spreadsheets/d/e/2PACX-1vQwylkNX2AWde-8G5WerF8wNO8kTFNqCtD4_S-TaekotOnLLjmz-9F0UPZw23s6Gj71BsvHAPx_j9Mw/pub?gid=0&single=true&output=csv"
HOSTS = ["docs.google.com", "doc-0c-7s-sheets.googleusercontent.com"]
FIELDS = ("event_name description start_date end_date venue_name venue_address "
          "organiser website_url image_url").split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def parse(text):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != FIELDS or "\ufffd" in text or "\x00" in text:
        raise ValueError("Unrecognised calendar export")
    rows = []
    for fields in reader:
        if len(fields) != len(FIELDS) or not fields[0].strip():
            raise ValueError(f"Incomplete calendar row near line {reader.line_num}")
        name, _, start, end, venue, address, _, link, _ = (s.strip() for s in fields)
        try:
            first = datetime.strptime(start, "%d/%m/%Y").date()
            last = datetime.strptime(end, "%d/%m/%Y").date() if end else first
        except ValueError:
            raise ValueError(f"Unknown date near line {reader.line_num}") from None
        if last < first:
            raise ValueError("Event ends before its start")
        # A few website fields have no scheme. Never fetch or infer a link.
        url = urlsplit(link)
        if url.scheme not in ("https", "http") or not url.hostname or url.username is not None:
            link = None
        rows.append(dict(name=name, start_date=first.isoformat(), end_date=last.isoformat(),
                         venue=venue or None, address=address or None, website=link))
    if not rows:
        raise ValueError("Empty event calendar")
    return sorted(rows, key=lambda row: row["start_date"])


def calendar():
    page = nzfetch.fetch_text(PAGE, allowed_hosts=["www.triathlon.kiwi"], max_bytes=2_000_000, timeout=12)
    if re.findall(r"SHEET_CSV_URL:\s*'([^']+)'", page) != [EXPORT]:
        raise ValueError("Tri NZ no longer points to the expected public calendar")
    raw, content_type, _ = nzfetch.fetch_bytes(EXPORT, allowed_hosts=HOSTS, max_bytes=2_000_000, timeout=15)
    if content_type.split(";")[0] != "text/csv":
        raise ValueError("Expected the public calendar CSV")
    return parse(raw.decode("utf-8-sig"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", metavar="YYYY-MM-DD", help="NZ day within the event, inclusive")
    parser.add_argument("--search", help="substring of name, venue or address")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.search.strip()) if args.search is not None else ""
        if args.search is not None and not term:
            raise Invalid("Enter a nonempty search term")
        if args.on is not None:
            try:
                if datetime.strptime(args.on, "%Y-%m-%d").date().isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use a valid YYYY-MM-DD date") from None
        events = calendar()
        rows = [r for r in events if (not args.on or r["start_date"] <= args.on <= r["end_date"])
                and any(term in fold(r[key] or "") for key in ("name", "venue", "address"))]
        if not rows:
            raise Invalid("No matching listing. Event coverage is unknown.")
        latest = max(r["end_date"] for r in events)
        note = "Calendar listings only. Update date, coverage and cancellations unknown."
        if latest < datetime.now(NZ).date().isoformat():
            note = "Historical calendar only. " + note
        meta = provenance(PAGE, "Triathlon New Zealand", latest_data=latest)
        meta.update(export_url=EXPORT, listed=len(events), matches=len(rows), paging_complete=True,
                    partial=True, time_zone="Pacific/Auckland", warning=note)
        result = result_envelope(rows, meta)
    except (ValueError, csv.Error, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, str(exc), provenance(PAGE, "Triathlon New Zealand"),
                                retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], PAGE, file=sys.stderr)
    else:
        print(f"{PAGE} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(events)} listings | NZ dates")
        print(note)
        for row in rows:
            dates = row["start_date"]
            if row["end_date"] != dates:
                dates += " to " + row["end_date"]
            print(dates, row["name"], row["venue"] or "venue unknown",
                  row["address"] or "address unknown", row["website"] or "link unknown", sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
