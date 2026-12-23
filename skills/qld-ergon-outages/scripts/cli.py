#!/usr/bin/env python3
"""Read Ergon Energy Network's regional Queensland outage text view."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.ergon.com.au/network/outages/outage-finder/outage-finder-text-view"
AEST = timezone(timedelta(hours=10))
SCOPE = ("Ergon text view only, including any scheduled entries. Times in Queensland AEST (UTC+10). "
         "Customer counts apply to whole events. Coverage, restoration and supply to a property are "
         "unknown. Updates may be delayed during storms. Check the linked register.")
COUNCIL = "<div class='lga-header lga-heading-text'><h2>"
EVENT = '<li class="outage-container '
LOCATIONS = (r"<div class='suburb-and-street'><div class='suburb-data'>([^<]+)</div>"
             r"<div class='street-data'>([^<]*)</div></div>")
LABELS = r'<span class="label">([^<]+)</span><span class="(?:customers-number )?value">([^<]*)</span>'


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    return " ".join(html.unescape(value).split())


def parse_event(block, council):
    head = re.match(r'\w+" data-postcode="([^"]+)" data-outageid="([^"]+)" data-suburb="([^"]+)">', block)
    if not head:
        raise ValueError("missing event attributes")
    codes = [c.strip() for c in head[1].split(",")]
    if not all(re.fullmatch(r"[0-9]{4}", c) for c in codes):
        raise ValueError("unexpected postcode")
    locations = [dict(suburb=clean(name), streets=clean(streets) or None)
                 for name, streets in re.findall(LOCATIONS, block)]
    expected = {clean(v).casefold() for v in head[3].split(",")}
    if (not locations or len(locations) != block.count("class='suburb-and-street'")
            or {r["suburb"].casefold() for r in locations} != expected or "" in expected):
        raise ValueError("incomplete suburb or street details")
    pairs = re.findall(LABELS, block)
    fields = {clean(k): clean(v) for k, v in pairs}
    core = {"Type", "Event ID", "Start time", "Customers affected", "Reason", "Status"}
    if (len(pairs) != 7 or len(fields) != 7 or not core.issubset(fields)
            or block.count('class="label"') != 7 or not all(fields.values())):
        raise ValueError("missing or changed outage details")
    timing, = fields.keys() - core
    if timing not in ("Est. fix time", "Next update", "End time", "Est. end time"):
        raise ValueError("unknown event time label")
    if fields["Event ID"] != head[2] or fields["Type"] not in ("UNPLANNED", "PLANNED"):
        raise ValueError("inconsistent event ID or type")
    count = fields["Customers affected"]
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", count):
        raise ValueError("unrecognised customer count")
    start = datetime.strptime(fields["Start time"], "%d/%m/%Y %H:%M").replace(tzinfo=AEST)
    return dict(event_id=head[2], council=council, locations=locations, postcodes=codes,
                outage_type=fields["Type"], start=start.isoformat(), customers_affected=int(count.replace(",", "")),
                timing_label=timing, timing_value=fields[timing], reason=fields["Reason"], event_status=fields["Status"])


def parse(page, now):
    marker = '<div class="results-container row"><ul class=\'results\'>'
    if page.count(marker) != 1 or "</html>" not in page or re.search(r'rel=["\x27]next["\x27]', page):
        raise ValueError("missing, incomplete or paged register")
    stamps = re.findall(r"id='hiddenDate'>([0-9.]+)</div>", page)
    if len(stamps) != 1:
        raise ValueError("missing or ambiguous register timestamp")
    updated = datetime.fromtimestamp(float(stamps[0]), AEST)
    if not -timedelta(minutes=2) <= now - updated <= timedelta(minutes=30):
        raise ValueError(f"stale or future register update {updated.isoformat()}")
    listing, options = page.split(marker)[1].split("<div class='lgaOptionValues'>")
    controls = options.split("id='hiddenDate'")[0]
    names = [clean(n) for n in re.findall(r"<option [^>]+>([^<]+)</option>", controls)]
    rows, councils = [], []
    for group in listing.split(COUNCIL)[1:]:
        label, *events = group.split(EVENT)
        council = clean(label.split("</h2>")[0])
        if not council or not events:
            raise ValueError("council lacks name or event details")
        councils.append(council)
        rows.extend(parse_event(block, council) for block in events)
    if not rows:
        raise ValueError(f"empty register at {updated.isoformat()}, outage status unknown")
    if (sorted(councils) != sorted(names) or len(rows) != page.count('data-outageid=')
            or len({r["event_id"] for r in rows}) != len(rows)):
        raise ValueError("missing or duplicate council or event data")
    return updated, rows


def search(args):
    if not 1 <= args.limit <= 1000:
        raise InputError("--limit must be 1 to 1000")
    if args.query is not None and not args.query.strip():
        raise InputError("provide a nonblank search term")
    term = args.query.strip().casefold() if args.query else None
    if term and term.isdecimal() and len(term) != 4:
        raise InputError("use a four-digit postcode")
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.ergon.com.au"}, timeout=12, max_bytes=8_000_000)
    updated, rows = parse(page, datetime.now(AEST))
    matches = []
    for row in rows:
        names = [row["council"]] + [loc["suburb"] for loc in row["locations"]]
        if (not term or term in row["postcodes"] or term == row["event_id"].casefold()
                or any(term in name.casefold() for name in names)):
            matches.append(row)
    if not matches:
        raise InputError(f"no match in the {updated.isoformat()} register. Supply unknown")
    kept = matches[:args.limit]
    meta = provenance(URL, "Ergon Energy Network", licence="Ergon Energy terms of use", latest_data=updated.isoformat())
    meta.update(listed_events=len(rows), matched=len(matches), returned=len(kept),
                truncated=len(matches) > len(kept), coverage_complete=False, scope=SCOPE)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"Ergon | {meta['returned']}/{meta['matched']} matches | updated {meta['latest_data']}")
    print(f"{URL} (retrieved {meta['retrieved_at']})")
    print(SCOPE)
    for row in payload["results"]:
        print(f"\n{row['event_id']} | {row['outage_type']} | {row['council']} | {', '.join(row['postcodes'])}")
        for loc in row["locations"]:
            print(loc["suburb"], "|", loc["streets"] or "streets unknown")
        print(row["customers_affected"], "customers |", row["reason"], "|", row["event_status"])
        print("Start", row["start"], "|", row["timing_label"], row["timing_value"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of suburb or council, exact postcode or event ID")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if "--json" in argv:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        code, message = 6, f"cannot verify Ergon register: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, "Ergon Energy Network"), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
