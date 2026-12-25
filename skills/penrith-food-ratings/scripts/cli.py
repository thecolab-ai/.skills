#!/usr/bin/env python3
"""Read one page of Penrith City Council's public Scores on Doors search."""
import html
import re
import unicodedata
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.penrithcity.nsw.gov.au"
SOURCE = f"https://{HOST}/component/pcc_scoresondoors/?task=businesses.autocomplete&format=json"
OWNER = "Penrith City Council"
CREDIT = "© Penrith City Council. Commercial use restricted. See council disclaimer."
NOTE = ("Published inspections only. Current safety, trading status and unlisted ratings unknown. "
        "Check inspection, expiration and record creation dates. Overall update time unknown.")
ADDRESS = ("unit_no", "complex", "street_no", "street", "suburb", "state", "post_code")
SIZE = 50


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    if not isinstance(value, str):
        raise ValueError("Invalid text")
    return " ".join(value.split())


def record(item, args, today):
    name = clean(item["name"])
    fields = [clean(item[f]) for f in ADDRESS]
    address = " ".join(filter(None, fields))
    if not name or not fields[3] or not fields[4] or fields[5] != "NSW":
        raise ValueError("Missing name or unexpected address")
    stars = item["rating"]
    if type(stars) is not int or stars not in (3, 4, 5) or (args.stars and args.stars != stars):
        raise ValueError("Missing or unexpected rating")
    inspected, expires, created = (datetime.strptime(item[key], "%Y-%m-%d %H:%M:%S").date()
                                   for key in ("inspection", "expiration", "created"))
    if (inspected.strftime("%d/%m/%y") != item["inspection_formatted"] or inspected >= expires
            or inspected > today or created > today):
        raise ValueError("Inconsistent source dates")
    return dict(name=name, address=address, stars=stars, inspection=inspected.isoformat(),
                expiration=expires.isoformat(), record_created=created.isoformat(),
                expiration_reached=expires <= today, older_record=created < today - timedelta(days=90))


def parse(data, args, url, today):
    start, total, limit, items = (data[key] for key in ("start", "total", "limit", "items"))
    if data.get("error") or data.get("errors"):
        raise ValueError("The council search reports an error")
    if (not all(type(v) is int and v >= 0 for v in (start, total, limit)) or limit != SIZE
            or not isinstance(items, list) or len(items) != min(limit, max(0, total - start))):
        raise ValueError("Invalid or incomplete results page")
    meta = provenance(url, OWNER, licence=CREDIT)
    meta.update(total=total, council_candidates=total, offset=args.offset, as_of_sydney=today.isoformat(), warning=NOTE)
    if total and args.offset >= total:
        return error_envelope(2, "Offset beyond council candidates", meta)
    if start != args.offset and (total or start):  # An empty search always answers from 0.
        raise ValueError("Unexpected results offset")
    rows, skipped, seen = [], [], set()
    for pos, item in enumerate(items, start + 1):
        try:
            if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] in seen:
                raise ValueError("Missing or repeated identifier")
            seen.add(item["id"])
            rows.append(record(item, args, today))
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(dict(position=pos, name=item.get("name") if isinstance(item, dict) else None,
                                reason=str(exc)))
    verified = len(rows)
    term = plain(args.search)
    rows = [r for r in rows if term in plain(r["name"]) or term in plain(r["address"])]
    end = start + len(items)
    older = sum(row["older_record"] for row in rows)
    expired = sum(row["expiration_reached"] for row in rows)
    meta.update(returned=len(rows), nonmatching_count=verified - len(rows),
                skipped_count=len(skipped), skipped=skipped, older_records=older,
                expiration_reached_count=expired, partial=bool(skipped or older or expired),
                next_offset=end if end < total else None, paging_complete=end == total)
    if not total:
        meta["warning"] += " No ratings listed. Food safety status is unknown."
        return result_envelope([], meta)
    if not verified:
        return error_envelope(6, "No verified ratings on page", meta)
    if not rows:
        message = "No verified text match on this page"
        return error_envelope(6, message + ", and some rows could not be read", meta) if skipped else error_envelope(2, message, meta)
    return result_envelope(rows, meta)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="business name, suburb or address fragment")
    parser.add_argument("--stars", type=int, choices=(3, 4, 5))
    parser.add_argument("--offset", type=int, default=0, help="result offset in multiples of 50")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        if args.offset < 0 or args.offset % SIZE or args.offset > 100000:
            raise InputError("Use a nonnegative multiple of 50 up to 100000")
        if args.search is not None and (not 1 <= len(args.search) <= 100 or not args.search.isprintable()
                                        or not any(c.isalnum() for c in args.search)):
            raise InputError("Enter 1–100 printable characters including letters or digits")
        args.search = clean(args.search or "")
        params = dict(search=args.search, start=args.offset)
        if args.stars:
            params["rating"] = args.stars
        url += "&" + urlencode(params)
        data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=500000, same_page=True))
        return parse(data, args, url, datetime.now(ZoneInfo("Australia/Sydney")).date())
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, TypeError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify council ratings: {exc}", provenance(url, OWNER))


def page_summary(meta):
    return (OWNER + " | {returned} matches on page | {total} council candidates overall | "
            "offset {offset} | next offset {next_offset}").format(**meta)


def main(argv):
    data = query(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if "next_offset" in meta:
            print(page_summary(meta), file=sys.stderr)
            if meta["skipped"]:
                print("Partial | skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
            print(meta["source_url"], "retrieved", meta["retrieved_at"], CREDIT, file=sys.stderr)
    else:
        print(page_summary(meta))
        print(meta["warning"], "Sydney date", meta["as_of_sydney"])
        if meta["partial"]:
            print("Partial | skipped", meta["skipped_count"], meta["skipped"],
                  "| created over 90 days ago", meta["older_records"], "| expiry reached", meta["expiration_reached_count"])
        for row in data["results"]:
            print(row["name"], row["address"], f"{row['stars']} stars", "inspected " + row["inspection"],
                  "expiry " + row["expiration"] + (" (reached)" if row["expiration_reached"] else ""),
                  "record created " + row["record_created"] + (" (older)" if row["older_record"] else ""), sep=" | ")
        print(meta["source_url"], "retrieved", meta["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
