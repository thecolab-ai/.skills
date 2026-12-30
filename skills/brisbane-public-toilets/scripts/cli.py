#!/usr/bin/env python3
"""Read one Brisbane public toilet directory page with hours and access notes."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/public-toilets-in-brisbane"
OWNER = "Brisbane City Council"
FLAGS = ("parking parkingaccessible keyrequired mlak24 mlakafterhours paymentrequired adultchange "
         "changingplaces byosling acshower acmlak babychange babycareroom male female unisex allgender "
         "ambulant accessible lhtransfer rhtransfer sharpsdisposal drinkingwater sanitarydisposal "
         "menspaddisposal shower").split()
NOTES = "addressnote parkingnote accessnote adultchangenote babychangenote openinghoursnote toiletnote".split()
DUMP_FLAGS = ("dumppoint", "dpwashout", "dpafterhours")
NOTICE = ("Directory only. Opening and access unverified. Hours are Brisbane AEST. "
          "The Commonwealth does not guarantee accuracy, currency or completeness and accepts no risk.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class OutsideQuery(ValueError):
    """A valid row outside the requested filters means we cannot trust this page."""


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    area = p.add_mutually_exclusive_group(required=True)
    area.add_argument("--suburb", help="full Brisbane suburb name")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--accessible", action="store_true")
    p.add_argument("--baby-change", action="store_true", dest="babychange")
    p.add_argument("--changing-places", action="store_true", dest="changingplaces")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 10000 - args.limit:
        p.error("limit must be 1–100 and offset 0 to 10000 minus limit")
    if args.bbox:
        west, south, east, north = args.bbox
        where = f"in_bbox(geopoint,{south},{west},{north},{east})"
    else:
        args.suburb = plain(args.suburb)
        # This is the hyphenated suburb in the Brisbane extract.
        if args.suburb == "mount coot tha":
            args.suburb = "mount coot-tha"
        if (not any(c.isalpha() for c in args.suburb) or len(args.suburb) > 100
                or any(not c.isalpha() and c not in " -." for c in args.suburb)):
            p.error("supply a literal suburb name")
        where = f'lower(town)="{args.suburb.lower()}"'
    args.required = [flag for flag in ("accessible", "babychange", "changingplaces") if getattr(args, flag)]
    for flag in args.required:
        where += f' and {flag}="True"'
    params = dict(where=where, order_by="facilityid", limit=args.limit, offset=args.offset)
    return args, URL + "/records?" + urlencode(params)


def record(row, args):
    item = {}
    for key in ("facilityid", "name", "town", "address1", "facilitytype", "openinghours", "url", *NOTES):
        value = row[key]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"invalid {key}")
        item[key] = value.strip() or None if value else None
    if not item["facilityid"] or not item["facilityid"].isdigit() or not item["name"] or not item["town"]:
        raise ValueError("missing facility identity")
    link = urlsplit(item["url"] or "")
    if (link.scheme != "https" or link.netloc != "toiletmap.gov.au" or link.query or link.fragment
            or link.path != "/facility/" + item["facilityid"]):
        raise ValueError("unexpected facility link")
    for key in (*FLAGS, *DUMP_FLAGS):
        value = row.get(key) if key in DUMP_FLAGS else row[key]
        if value not in ("True", "False", None):
            raise ValueError(f"unknown {key} value")
        item[key] = None if value is None else value == "True"
    note = row.get("dumppointnote")
    if note is not None and not isinstance(note, str):
        raise ValueError("invalid dump point note")
    item["dumppointnote"] = note
    lon, lat = row["geopoint"]["lon"], row["geopoint"]["lat"]
    if not (152 < lon < 154 and -28 < lat < -27):
        raise ValueError("unexpected Brisbane coordinates")
    if args.bbox:
        west, south, east, north = args.bbox
        if not (west <= lon <= east and south <= lat <= north):
            raise OutsideQuery("point outside bounding box")
    elif plain(item["town"]) != plain(args.suburb):
        raise OutsideQuery("unexpected suburb")
    if not all(item[key] for key in args.required):
        raise OutsideQuery("facility outside requested filters")
    return dict(item, longitude=lon, latitude=lat)


def parse(data, args):
    total, rows = data["total_count"], data["results"]
    if set(data) != {"total_count", "results"}:
        raise ValueError("Unrecognised council response")
    if type(total) is not int or total < 0 or not isinstance(rows, list):
        raise ValueError("invalid results or total_count")
    if args.offset and args.offset >= total:
        raise InvalidInput(f"offset outside {total} matching records")
    if len(rows) != min(args.limit, total - args.offset):
        raise ValueError("incomplete directory page")
    records, skipped, seen = [], [], set()
    for i, row in enumerate(rows, args.offset + 1):
        try:
            item = record(row, args)
            if item["facilityid"] in seen:
                raise ValueError("duplicate facility ID")
            seen.add(item["facilityid"])
            records.append(item)
        except OutsideQuery:
            raise
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError) as exc:
            label = row.get("name") if isinstance(row, dict) else None
            name = label if isinstance(label, str) and label.strip() else "unnamed"
            skipped.append(f"row {i} ({name}) - {exc}")
    if skipped and not records:
        raise ValueError(f"Skipped {len(skipped)} invalid records: " + " | ".join(skipped))
    end = args.offset + len(rows)
    page = dict(total_count=total, offset=args.offset, returned=len(records),
                next_offset=end if end < total else None, paging_finished=end == total,
                partial=len(records) < total, warning=NOTICE)
    if skipped:
        page.update(skipped_count=len(skipped), skipped=skipped, partial=True)
        page["warning"] += f" Skipped {len(skipped)} invalid records: " + " | ".join(skipped)
    for item in records:
        if not any(item[k] for k in ("male", "female", "unisex", "allgender", "accessible", "ambulant")):
            detail = "lists a dump point with" if item["dumppoint"] else "has"
            page["warning"] += f" {item['name']} {detail} no toilet type indicated."
    return records, page


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         timeout=10, allowed_hosts=[HOST], max_bytes=600000)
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
    print(f"{len(rows)} of {meta['total_count']} facilities | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    labels = {None: "unknown", True: "yes", False: "no"}
    for r in rows:
        print(f"{r['name']} | {r['address1'] or 'address unknown'}, {r['town']} | {r['url']}")
        print(f"  Listed hours {r['openinghours'] or 'unknown'}")
        print("  " + " | ".join(f"{key} {labels[r[key]]}" for key in
                                ("accessible", "babychange", "changingplaces", "keyrequired",
                                 "mlak24", "mlakafterhours", "paymentrequired")))
        if r["changingplaces"] or r["adultchange"]:
            print("  " + " | ".join(f"{key} {labels[r[key]]}" for key in
                                    ("adultchange", "byosling", "acshower", "acmlak", "lhtransfer", "rhtransfer")))
        if r["dumppoint"]:
            print("  " + " | ".join(f"{key} {labels[r[key]]}" for key in DUMP_FLAGS))
        for key in (*NOTES, "dumppointnote"):
            if r[key]:
                print(f"  {key} — {r[key]}")


def feature(row):
    return {"type": "Feature", "properties": row,
            "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args, url = arguments(argv)
        processed = fetch(URL)["metas"]["default"]["data_processed"]
        updated = datetime.fromisoformat(processed.replace("Z", "+00:00"))
        if updated.tzinfo is None or updated > datetime.now(timezone.utc):
            raise ValueError("directory data processing time missing, stale or in the future")
        rows, page = parse(fetch(url), args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=processed)
    meta.update(page)
    if not rows:
        meta["warning"] += " No matching facilities listed. Availability unknown."
    if datetime.now(timezone.utc) - updated > timedelta(days=3):
        meta["warning"] += " Stale council data. Current details unknown."
    meta["attribution"] = ("Brisbane City Council, based on National Public Toilet Map, Department of Health "
                           "and Aged Care, Australia (CC BY 3.0 AU), and ABS data")
    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
