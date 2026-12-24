#!/usr/bin/env python3
"""Read one page of Brisbane food permits and published Eat Safe ratings."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/food-safety-permits"
OWNER = "Brisbane City Council"
FIELDS = ("business_name,business_address_line_1,business_address_line_2,"
          "business_address_suburb,eat_safe_rating,permit_name")
NOTICE = ("Display is optional for eligible businesses. A missing rating is unknown. "
          "Match the trading name and address before quoting a rating.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def term(value):
    clean = value.strip()
    if not clean.isprintable() or not any(c.isalnum() for c in clean) or len(clean) > 120:
        raise argparse.ArgumentTypeError("use up to 120 printable characters including a letter or digit")
    return clean


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--name", type=term, help="part of trading name")
    p.add_argument("--suburb", type=term, help="whole suburb name")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0, help="matching records to skip")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not args.name and not args.suburb:
        p.error("supply --name or --suburb")
    if not 1 <= args.limit <= 100 or not 0 <= args.offset:
        p.error("limit must be 1–100 and offset must be non-negative")
    params = dict(select=FIELDS, order_by="business_name,business_address_suburb,business_address,index")
    return args, URL + "/exports/json?" + urlencode(params)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("invalid business field")
    return value.strip()


def parse(data, args, expected):
    if (type(expected) is not int or expected <= 0 or not isinstance(data, list)
            or len(data) != expected):
        raise ValueError("incomplete or changing permit export")
    # ODS LIKE matches words. It misses substrings and includes adjacent suburbs.
    matches = []
    for row in data:
        name, suburb = text(row["business_name"]), text(row["business_address_suburb"])
        if args.name and args.name.casefold() not in name.casefold():
            continue
        if args.suburb and args.suburb.casefold() != suburb.casefold():
            continue
        matches.append((row, name, suburb))
    total = len(matches)
    if total == 0:
        raise InvalidInput("no matching permit records, check spelling or broaden the search")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matching records")
    records = []
    for row, name, suburb in matches[args.offset:args.offset + args.limit]:
        lines = [row["business_address_line_1"], row["business_address_line_2"]]
        address = [text(line) for line in lines if line is not None]
        permits = row["permit_name"]
        if not isinstance(permits, list) or not permits:
            raise ValueError("missing permit category")
        rating = row["eat_safe_rating"]
        if rating not in (None, "3", "4", "5"):
            raise ValueError("unexpected Eat Safe rating")
        records.append(dict(business_name=name, address_lines=address, suburb=suburb,
                            permits=[text(v) for v in permits], published_stars=int(rating) if rating else None))
    end = args.offset + len(records)
    return records, dict(total_count=total, offset=args.offset, returned=len(records),
                         next_offset=end if end < total else None, paging_finished=end == total,
                         partial=len(records) < total, warning=NOTICE)


def fetch(url):
    return nzfetch.fetch_json(url, timeout=20, allowed_hosts=[HOST], max_bytes=4000000)


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | "
          f"data processed {meta['latest_data']}\n{NOTICE}")
    print(f"{len(rows)} of {meta['total_count']} records | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    for row in rows:
        stars = f"{row['published_stars']} stars" if row["published_stars"] else "rating unknown"
        print(f"{row['business_name']} | {', '.join(row['address_lines']) or 'address unknown'}, "
              f"{row['suburb']} | {', '.join(row['permits'])} | {stars}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    try:
        args, url = arguments(argv)
        details = fetch(URL)["metas"]["default"]
        processed = details["data_processed"]
        updated = datetime.fromisoformat(processed.replace("Z", "+00:00"))
        if updated.tzinfo is None or not timedelta(0) <= datetime.now(timezone.utc) - updated <= timedelta(days=3):
            raise ValueError("permit data processing time missing, stale or in the future")
        rows, page = parse(fetch(url), args, details["records_count"])
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid permit data: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=processed)
    meta.update(page)
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
