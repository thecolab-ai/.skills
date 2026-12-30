#!/usr/bin/env python3
"""Read one page of Brisbane food permits and published Eat Safe ratings."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def term(value):
    clean = re.sub(r"[^\S\r\n\t]", " ", value.strip())
    if not clean.isprintable() or not any(c.isalnum() for c in plain(clean)) or len(clean) > 120:
        raise argparse.ArgumentTypeError("use up to 120 printable characters including a letter or digit")
    return clean


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--name", type=term, help="part of trading name")
    p.add_argument("--suburb", type=term, help="whole suburb name")
    p.add_argument("--address", type=term, help="part of the listed address, e.g. street or centre")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0, help="matching records to skip")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not args.name and not args.suburb and not args.address:
        p.error("supply --name, --suburb or --address")
    if not 1 <= args.limit <= 100 or not 0 <= args.offset:
        p.error("limit must be 1–100 and offset must be non-negative")
    params = dict(select=FIELDS, order_by="business_name,business_address_suburb,business_address,index")
    return args, URL + "/exports/json?" + urlencode(params)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("invalid business field")
    return value.strip()


def parse(data, args, expected):
    if (type(expected) is not int or expected < 0 or not isinstance(data, list)
            or len(data) != expected):
        raise ValueError("incomplete or changing permit export")
    # ODS LIKE matches words. It misses substrings and includes adjacent suburbs.
    name_query, suburb_query, address_query = map(plain, (args.name, args.suburb, args.address))
    matches, skipped = [], []
    for i, row in enumerate(data, 1):
        try:
            name, suburb = text(row["business_name"]), text(row["business_address_suburb"])
            if name_query and name_query not in plain(name):
                continue
            if suburb_query and suburb_query != plain(suburb):
                continue
            lines = [row["business_address_line_1"], row["business_address_line_2"]]
            address = [text(line) for line in lines if line is not None]
            if address_query and address_query not in plain(" ".join(address)):
                continue
            permits = row["permit_name"]
            if not isinstance(permits, list) or not permits:
                raise ValueError("missing permit category")
            rating = row["eat_safe_rating"]
            if rating not in (None, "3", "4", "5"):
                raise ValueError("unexpected Eat Safe rating")
            matches.append(dict(business_name=name, address_lines=address, suburb=suburb,
                                permits=[text(v) for v in permits], published_stars=int(rating) if rating else None))
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError) as exc:
            label = row.get("business_name") if isinstance(row, dict) else None
            name = label if isinstance(label, str) and label.strip() else "unnamed"
            skipped.append(f"row {i} ({name}) - {exc}")
    total = len(matches)
    if not expected and not args.offset:
        return [], dict(total_count=0, offset=0, returned=0, next_offset=None, paging_finished=True,
                        partial=False, warning="No permits listed. Permit and rating status unknown. " + NOTICE)
    if not total and skipped:
        raise ValueError(f"Skipped {len(skipped)} invalid records: " + " | ".join(skipped))
    if total == 0:
        raise InvalidInput("no matching permit records, check spelling or broaden the search")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matching records")
    records = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(records)
    page = dict(total_count=total, offset=args.offset, returned=len(records),
                next_offset=end if end < total else None, paging_finished=end == total,
                partial=len(records) < total, warning=NOTICE)
    if skipped:
        page.update(skipped_count=len(skipped), skipped=skipped, partial=True)
        page["warning"] += f" Skipped {len(skipped)} invalid records: " + " | ".join(skipped)
    return records, page


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         timeout=20, allowed_hosts=[HOST], max_bytes=4000000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and "metas" in data:
        if (data.get("dataset_id") != requested.path.rsplit("/", 1)[-1] or data.get("data_visible") is False
                or "error" in data or "errors" in data):
            raise ValueError("Unexpected council dataset metadata")
    return data


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | "
          f"data processed {meta['latest_data']}\n{meta['warning']}")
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
        if updated.tzinfo is None or updated > datetime.now(timezone.utc):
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
    if datetime.now(timezone.utc) - updated > timedelta(days=3):
        meta["warning"] += " Stale council data. Current details unknown."
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
