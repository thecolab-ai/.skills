#!/usr/bin/env python3
"""Search one page of the Museums Victoria catalogue."""
import argparse
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://collections.museumsvictoria.com.au/"
API = ROOT + "api/search"
OWNER = "Museums Victoria"
TYPES = {"article": "articles", "item": "items", "species": "species", "specimen": "specimens"}
SCOPE = ("One catalogue page. Display locations may change. Missing location means unknown. "
         "Media rights are separate.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def required(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Missing record text")
    return text


def extract(record, args):
    kind = record["recordType"]
    ident = record["id"]
    if not re.fullmatch(TYPES[kind] + r"/\d+", ident):
        raise ValueError("Unexpected record ID")
    if args.type and kind != args.type or args.id and ident != args.id:
        raise ValueError("Returned record disagrees with filter")
    title = required(unescape(re.sub(r"<[^>]*>", "", required(record["displayTitle"]))).strip())
    stamp = required(record["dateModified"])
    if not stamp.endswith("Z") or datetime.fromisoformat(stamp[:-1] + "+00:00") > datetime.now(timezone.utc):
        raise ValueError("Invalid catalogue modification date")
    rights = record["licence"]
    licence = {key: required(rights[key]) for key in ("name", "shortName", "uri")}
    location = record.get("museumLocation")
    if location is not None:
        location = {key: required(location[key]) if location.get(key) else None
                    for key in ("venue", "gallery", "displayLocation")}
        if not any(location.values()):
            raise ValueError("Missing display location fields")
    if args.on_display and not location:
        raise ValueError("Display filter returned no location")
    return {"id": ident, "record_type": kind, "title": title, "url": ROOT + ident,
            "registration_number": record.get("registrationNumber"), "museum_location": location,
            "modified": stamp, "licence": licence}


def parse(data, args, meta):
    if data["status"] != 200:
        raise ValueError("Unexpected response status")
    header, records = data["headers"], data["response"]
    total, pages = header["totalResults"], header["totalPages"]
    if (type(total) is not int or type(pages) is not int or total < 0 or
            pages != (total + args.per_page - 1) // args.per_page or not isinstance(records, list)):
        raise ValueError("Inconsistent catalogue totals")
    if not total or args.page > pages:
        if records:
            raise ValueError("Records outside advertised page range")
        raise InputError(f"No records on this page ({total} matches, {pages} pages)")
    has_next = args.page < pages
    if (len(records) != min(args.per_page, total - (args.page - 1) * args.per_page)
            or ('rel="next"' in header["link"]) != has_next
            or ('rel="prev"' in header["link"]) != (args.page > 1)):
        raise ValueError("Truncated or inconsistent catalogue page")
    rows = [extract(r, args) for r in records]
    if len({r["id"] for r in rows}) != len(rows) or (args.id and total != 1):
        raise ValueError("Unexpected duplicate IDs")
    meta.update(total_matches=total, total_pages=pages, page=args.page, returned=len(rows),
                next_page=args.page + 1 if has_next else None, paging_complete=pages == 1,
                latest_data=max(r["modified"] for r in rows), scope=SCOPE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--query", help="catalogue search terms")
    choice.add_argument("--id", help="exact catalogue ID such as specimens/139139")
    parser.add_argument("--type", choices=TYPES)
    parser.add_argument("--on-display", action="store_true", help="catalogue display filter")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--per-page", type=int, default=10, help="1–25 records")
    parser.add_argument("--json", action="store_true")
    url = API
    try:
        args = parser.parse_args(argv)
        if args.page < 1 or not 1 <= args.per_page <= 25:
            raise InputError("Use a positive page and 1–25 records per page")
        if args.id is not None:
            if not re.fullmatch(r"(articles|items|species|specimens)/[1-9]\d*", args.id):
                raise InputError("Expected collection type and numeric ID, e.g. items/269559")
            params = {"id": args.id}
        else:
            if not args.query.strip().strip(",").strip():
                raise InputError("Supply search terms")
            params = {"query": args.query.strip()}
        if args.type:
            params["recordtype"] = args.type
        if args.on_display:
            params["ondisplay"] = "yes"
        params.update(envelope="true", page=args.page, perpage=args.per_page)
        url += "?" + urlencode(params)
        raw = nzfetch.fetch_json(url, allowed_hosts={"collections.museumsvictoria.com.au"},
                                 timeout=10, max_bytes=8_000_000)
        data = parse(raw, args, provenance(url, OWNER, licence="See each record's licence"))
    except InputError as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"source request failed: {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Unusable catalogue page. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(f"Page {args.page}/{meta['total_pages']} · {meta['returned']} of {meta['total_matches']} · {SCOPE}")
        for row in data["results"]:
            print(row["title"], row["registration_number"] or "", row["url"])
            place = row["museum_location"] or {}
            print("  Location", " / ".join(dict.fromkeys(filter(None, place.values()))) or "unknown")
            print("  Modified", row["modified"], row["licence"]["shortName"], row["licence"]["uri"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
