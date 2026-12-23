#!/usr/bin/env python3
"""Read the dated SA.GOV.AU River Murray ferry status tables."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = ("https://www.sa.gov.au/topics/boating-and-marine/river-murray-ferries/"
       "ferry-locations-and-operational-status")
PUBLISHER = "Government of South Australia"
LICENCE = "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
NOTE = ("Current service and access unknown. These are dated notices. Restrictions may have expired "
        "or changed. Alternative crossings are as printed and their availability is unconfirmed.")
CROSSINGS = {
    "Above lock 1": {"Cadell", "Lyrup", "Morgan", "Waikerie"},
    "Below lock 1": {"Mannum #1 downstream", "Mannum #2 upstream", "Narrung", "Purnong",
                     "Swan Reach", "Tailem Bend", "Walker Flat", "Wellington"},
}
HEADERS = ["Ferry locations", "Operational status", "Temporary closures / restrictions", "Alternative crossing"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def table_rows(body, reach):
    tables = [t for t in re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S) if t.strip()]
    if len(tables) != 1 or body.count("<table") != body.count("</table>"):
        raise ValueError(f"Missing or unexpected tables {reach.lower()}")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", tables[0], re.S)
    if len(rows) != len(CROSSINGS[reach]) + 1 or len(rows) != body.count("<tr"):
        raise ValueError(f"Incomplete or changed ferry roster {reach.lower()}")
    headings = re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)
    if [clean(h) for h in headings] != HEADERS:
        raise ValueError("Changed ferry table headings")
    results = []
    for row in rows[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 4 or row.count("<td") != 4 or re.search(r"<(?:img|svg)\b|(?:row|col)span=", row):
            raise ValueError("Changed ferry row layout")
        name, wording, notice, _ = map(clean, cells)
        if not name or not wording:
            raise ValueError("Missing ferry location or operational wording")
        alternatives = [clean(part) for part in re.split(r"</p>|<br\s*/?>", cells[3]) if clean(part)]
        results.append(dict(crossing=name, reach=reach, published_status=wording,
                            restrictions=notice or None, alternative_crossings=alternatives or None))
    if {r["crossing"] for r in results} != CROSSINGS[reach]:
        raise ValueError("Missing, renamed or duplicate ferry crossing")
    return results


def parse_page(page, now):
    sections = re.findall(r'<div id="ferry_status_\d+">(.*?)<h2>River Murray ferry locations map</h2>', page, re.S)
    if len(sections) != 1:
        raise ValueError("Missing or incomplete SA ferry status section")
    parts = re.split(r"<h2>(.*?)</h2>", sections[0], flags=re.S)
    if parts[1::2] != list(CROSSINGS):
        raise ValueError("Missing or changed Lock 1 sections")
    stamps = re.findall(r"<strong>Last updated:\s*(.*?)</strong>", parts[0], re.S)
    if len(stamps) != 1:
        raise ValueError("Missing or ambiguous ferry status date")
    text = clean(stamps[0])
    try:
        local = datetime.strptime(text.replace(".", ":"), "%I:%M %p, %d %B %Y")
    except ValueError as exc:
        raise ValueError("Unrecognised ferry status update date") from exc
    updated = local.replace(tzinfo=ZoneInfo("Australia/Adelaide"))
    if updated.utcoffset() != updated.replace(fold=1).utcoffset() or updated > now:
        raise ValueError("Ambiguous, invalid or future ferry status date")
    results = []
    for reach, body in zip(parts[1::2], parts[2::2]):
        results.extend(table_rows(body, reach))
    return updated.isoformat(), results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--crossing", help="case-insensitive substring, e.g. Mannum")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.crossing.strip().casefold() if args.crossing is not None else ""
        if args.crossing is not None and not term:
            raise InputError("Supply a non-empty crossing name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.sa.gov.au"}, timeout=15, max_bytes=500000)
        now = datetime.now(timezone.utc)
        updated, rows = parse_page(page, now)
        found = [r for r in rows if term in r["crossing"].casefold()]
        if not found:
            raise InputError("No matching crossing. Omit --crossing for the full list.")
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=updated, retrieved_at=now.isoformat())
        credit = f"The {PUBLISHER}, Ferry locations and operational status, sourced on {now.date()} UTC, {URL}"
        meta.update(attribution=credit, total_crossings=len(rows), returned=len(found), paging_complete=True,
                    latest_data_kind="status table last updated", assumed_zone="Australia/Adelaide", note=NOTE)
        data = result_envelope(found, meta)
    except (InputError, nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error fetching SA ferry notices: {exc}"
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Adelaide time zone data required"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{credit} · {LICENCE}")
        print(f"Status table updated {updated} (Adelaide assumed) · retrieved {meta['retrieved_at']}")
        print(f"{len(found)} of {len(rows)} crossings · {NOTE}")
        for row in found:
            print(f"\n{row['crossing']} ({row['reach']}) · published wording: {row['published_status']}")
            print(f"  Restrictions: {row['restrictions'] or 'unspecified'}")
            print("  Alternatives: " + " | ".join(row["alternative_crossings"] or ["unspecified"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
