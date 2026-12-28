#!/usr/bin/env python3
"""Look up objects in the National Museum of Australia Collection API."""
import argparse
from datetime import date, datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

API = "https://data.nma.gov.au/object"
OWNER = "National Museum of Australia"
NOTE = ("Records may contain outdated language or names of deceased Aboriginal and Torres Strait "
        "Islander people. Media rights are separate. Unspecified media rights are reserved.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid catalogue text")
    return value


def alternate_text(value):
    """Fold typography but keep the Museum's apostrophe and phrase syntax."""
    text = unicodedata.normalize("NFKD", html.unescape(value))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[\u02bb\u02bc\u2018-\u201b\u2032\uff07]", "'", text)
    text = re.sub('[\u201c-\u201f\u2033]', '"', text)
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).split())


def extract(item, args):
    details = item["_meta"]
    ident = required(item["id"])
    if item["type"] != "object" or not re.fullmatch("[0-9]+", ident) or args.id and ident != args.id:
        raise ValueError("Object identifier mismatch")
    modified = required(details["modified"])
    if date.fromisoformat(modified) > datetime.now(timezone.utc).date():
        raise ValueError("Future modification date")
    url = required(details["hasFormat"])
    if url != "https://collectionsearch.nma.gov.au/s/hw/EMU.EMUIRN/" + ident:
        raise ValueError("Catalogue link mismatch")
    versions = item.get("hasVersion", [])
    if not isinstance(versions, list) or args.media and not versions:
        raise ValueError("Media listing missing or inconsistent with filter")
    media = [{"id": required(v["id"]), "type": required(v["type"]),
              "rights_title": v.get("rightsTitle"), "rights_url": v.get("rights")} for v in versions]
    extent = item.get("extent")
    if extent is not None:
        if not isinstance(extent, dict):
            raise ValueError("Invalid catalogue extent")
        unit = extent.get("unitText")
        if unit is None or isinstance(unit, str) and not unit.strip():
            extent = {**extent, "unitText": None}
        else:
            required(unit)
    events = item.get("temporal")
    if events is None:
        events = []
    dates = [d for d in events if isinstance(d, dict)] if isinstance(events, list) else []
    return {"id": ident, "url": url, "title": required(item["title"]),
            "accession": required(item["identifier"]), "collection": item.get("collection", {}).get("title"),
            "materials": [required(m["title"]) for m in item.get("medium", [])], "extent": extent,
            "dates": dates, "dates_partial": dates != events,
            "physical_description": item.get("physicalDescription"),
            "description": item.get("description"),
            "modified": modified, "copyright": required(details["copyright"]),
            "licence": required(details["licence"]), "media": media}


def check_url(actual, expected):
    target, wanted = urlsplit(actual), urlsplit(expected)
    if (target.scheme != wanted.scheme or target.hostname != wanted.hostname
            or target.path.rstrip("/") != wanted.path.rstrip("/")
            or parse_qs(target.query, keep_blank_values=True) != parse_qs(wanted.query, keep_blank_values=True)):
        raise ValueError("Collection endpoint or search parameters changed")


def search_url(args, offset):
    params = {"text": args.query.strip()}
    if args.media:
        params["media"] = "*"
    return API + "?" + urlencode(dict(params, limit=args.limit, offset=offset))


def verified_empty(payload):
    return (isinstance(payload, dict) and payload.get("data") == []
            and payload.get("meta") == {"results": 0} and type(payload["meta"]["results"]) is int
            and payload.get("links", {}) == {} and not set(payload) - {"data", "meta", "links"})


def parse(payload, args, meta):
    items = payload["data"]
    if not isinstance(items, list):
        raise ValueError("Expected object list")
    total = 1 if args.id else payload["meta"]["results"]
    if type(total) is not int or total < 0:
        raise ValueError("Invalid catalogue count")
    if payload.get("error") is not None:
        raise ValueError("Collection API reported an error")
    if total == 0 and not verified_empty(payload):
        raise ValueError("Unrecognised empty collection reply")
    if args.offset and total <= args.offset and not items:
        raise InputError(f"No records at offset {args.offset} ({total} matches)")
    if len(items) != min(args.limit, total - args.offset):
        raise ValueError("Truncated or inconsistent page")
    end = args.offset + len(items)
    link = payload.get("links", {}).get("next")
    if end < total:
        check_url(urljoin(API, required(link)), search_url(args, end))
    elif link:
        raise ValueError("Unexpected additional page")
    rows, skipped, seen = [], [], set()
    for offset, item in enumerate(items, args.offset):
        try:
            row = extract(item, args)
            if row["id"] in seen:
                raise ValueError("Duplicate object")
            seen.add(row["id"])
            rows.append(row)
        except (ValueError, KeyError, TypeError, AttributeError):
            if args.id:
                raise
            ident = item.get("id") if isinstance(item, dict) else None
            if not isinstance(ident, str) or not re.fullmatch("[0-9]+", ident):
                ident = f"unknown at offset {offset}"
            skipped.append(ident)
    if items and not rows:
        raise ValueError(f"No readable objects on page. Skipped {', '.join(skipped)}")
    meta.update(total_matches=total, offset=args.offset, returned=len(rows), paging_complete=len(rows) == total,
                next_offset=end if end < total else None, latest_data=max((r["modified"] for r in rows), default=None),
                partial=bool(skipped), skipped_count=len(skipped), skipped_ids=skipped, notice=NOTE)
    if not total:
        meta["notice"] = "No objects listed. Collection coverage unknown. " + NOTE
    missing_dates = [row["id"] for row in rows if row["dates_partial"]]
    if missing_dates:
        meta["partial"] = True
        meta["notice"] += " Unreadable catalogue dates omitted for IDs " + ", ".join(missing_dates) + "."
    return result_envelope(rows, meta)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"data.nma.gov.au"}, timeout=12,
                                        max_bytes=5000000, accept="application/json,*/*", expect_json=True)
    check_url(final, url)
    return json.loads(body)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--query", help="Museum text search")
    choice.add_argument("--id", help="numeric museum object ID")
    parser.add_argument("--media", action="store_true", help="search only objects with linked media")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    url = API
    search = {}
    try:
        args = parser.parse_args(argv)
        if args.offset < 0 or not 1 <= args.limit <= 20:
            raise InputError("Use a nonnegative offset and a limit of 1 to 20")
        if args.id is not None:
            if not re.fullmatch("[1-9][0-9]*", args.id) or args.offset or args.media:
                raise InputError("Use a numeric object ID without media or offset filters")
            url += "/" + args.id
        else:
            if not any(c.isalnum() for c in args.query):
                raise InputError("Supply search terms")
            url = search_url(args, args.offset)
        raw = fetch_page(url)
        if args.query and verified_empty(raw):
            original = args.query.strip()
            alternate = alternate_text(original)
            if alternate != original and any(c.isalnum() for c in alternate):
                original_url = url
                args.query = alternate
                url = search_url(args, args.offset)
                search = dict(original_query=original, original_url=original_url, alternate_query=alternate,
                              alternate_url=url)
                time.sleep(1)
                raw = fetch_page(url)
                if verified_empty(raw):
                    url = original_url
        data = parse(raw, args, provenance(url, OWNER, licence="CC BY-NC 4.0 metadata. See each media item."))
    except InputError as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if exc.status == 404 and args.id and not exc.limited:
            data = error_envelope(2, "Object ID unavailable (HTTP 404)", provenance(url, OWNER))
        else:
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
            data = error_envelope(code, f"Source request failed. {exc}", provenance(url, OWNER),
                                  retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Unusable collection response. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if search:
        meta.update(search)
        summary = (f"No matches for {search['original_query']!r}. "
                   f"Also searched {search['alternate_query']!r}. ")
        if "error" in data:
            data["error"]["message"] = summary + data["error"]["message"]
        else:
            meta["notice"] = summary + meta["notice"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(meta["notice"])
        print(f"{meta['returned']} of {meta['total_matches']} at offset {args.offset}. "
              f"Next offset {meta['next_offset']}. Complete {meta['paging_complete']}")
        if meta["skipped_count"]:
            print("Partial results. Skipped", meta["skipped_count"], "unreadable objects:",
                  ", ".join(meta["skipped_ids"]))
        for row in data["results"]:
            print(row["id"], row["title"], row["accession"], row["url"])
            print("  Collection", row["collection"] or "unknown", "· Modified", row["modified"], row["licence"])
            print("  Materials", ", ".join(row["materials"]) or "unknown", "· Extent", row["extent"] or "unknown")
            if row["extent"] and row["extent"]["unitText"] is None:
                print("  Dimension unit unknown")
            for event in row["dates"]:
                print(" ", event.get("roleName") or "Catalogue event", event.get("title") or event)
            for field in ("description", "physical_description"):
                if row[field]:
                    print(" ", row[field])
            for m in row["media"]:
                print("  Media", m["id"], m["rights_title"] or "", m["rights_url"] or "rights URL unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
