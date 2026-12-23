#!/usr/bin/env python3
"""Find fixed public library branches in the latest Queensland directory snapshot."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.qld.gov.au"
API = f"https://{HOST}/api/3/action/"
URL = API + "package_show?id=public-libraries"
OWNER = "State Library of Queensland"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
NOTICE = "Directory snapshot only. Hours are listed AEST, current opening and holiday changes unknown."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--search", help="substring of branch name, locality or service, or exact postcode")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.search is not None:
        args.search = args.search.strip().casefold()
        if not args.search or (args.search.isdigit() and not re.fullmatch("4[0-9]{3}", args.search)):
            p.error("expected a name or four-digit Queensland postcode")
    if not args.search and not args.bbox:
        p.error("provide --search or --bbox")
    return args


def fetch(url):
    data = nzfetch.fetch_json(url, timeout=12, allowed_hosts=[HOST], max_bytes=2000000)
    if data["success"] is not True:
        raise ValueError("Queensland API did not return success")
    return data["result"]


def resource(package, year):
    editions = []
    for item in package["resources"]:
        if item["format"].upper() == "CSV":
            match = re.fullmatch(r"Queensland Public Libraries (?:[A-Za-z]+ )?(\d{4})", item["name"])
            if not match:
                raise ValueError("unknown directory edition")
            editions.append((int(match[1]), item))
    newest = max(y for y, _ in editions)
    if not year - 2 <= newest <= year:
        raise ValueError("directory edition stale or in the future")
    latest = [item for y, item in editions if y == newest]
    if len(latest) != 1 or latest[0]["datastore_active"] is not True:
        raise ValueError("latest snapshot ambiguous or unavailable")
    item = latest[0]
    datetime.fromisoformat(item["last_modified"])
    if not re.fullmatch(r"[a-f0-9-]{36}", item["id"]):
        raise ValueError("invalid directory resource ID")
    return item


def field(value, optional=False):
    if optional and value in (None, "", "-"):
        return None
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("missing or malformed directory field")
    return value.strip()


def parse(data, args):
    rows, total = data["records"], data["total"]
    if (type(total) is not int or total <= 0 or not isinstance(rows, list) or len(rows) != total
            or len({r["_id"] for r in rows}) != total):
        raise ValueError("empty, duplicate or incomplete directory page")
    matches = []
    for r in rows:
        kind = field(r["Branch Type"])
        if kind in ("Administration", "Mobile"):
            continue
        if kind not in ("Branch", "Community", "Local studies collection", "Other"):
            raise ValueError("unknown branch type")
        name, place, service = (field(r[k]) for k in ("Branch Name", "Address Locality", "Name of Library Service"))
        postcode = str(r["Address Postcode"])
        if not re.fullmatch("4[0-9]{3}", postcode):
            raise ValueError("invalid branch postcode")
        lon, lat = r["Longitude (Decimal)"], r["Latitude (Decimal)"]
        if not (137 <= lon <= 155 and -30 <= lat <= -9):
            raise ValueError("invalid branch coordinates")
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= lon <= east and south <= lat <= north):
                continue
        if args.search:
            if args.search.isdigit():
                if args.search != postcode:
                    continue
            elif not any(args.search in s.casefold() for s in (name, place, service)):
                continue
        matches.append(dict(branch=name, branch_type=kind, service=service, locality=place,
                            address=field(r["Address Line 1"]), postcode=postcode,
                            phone=field(r["Phone"], True), wifi=field(r["WiFi Availability"], True),
                            hours={day: field(r[day], True) for day in DAYS}, longitude=lon, latitude=lat))
    if not matches:
        raise InvalidInput("no fixed branch matched in this snapshot, check name, postcode or bounds")
    return sorted(matches, key=lambda x: x["branch"])


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | {meta['edition']} | "
          f"{len(rows)} matches, all {meta['directory_count']} entries checked\n{NOTICE}")
    for r in rows:
        print(f"{r['branch']} ({r['branch_type']}) | {r['service']}\n"
              f"  {r['address']}, {r['locality']} {r['postcode']} | "
              f"{r['phone'] or 'phone unknown'} | WiFi {r['wifi'] or 'unknown'}")
        print("  " + " | ".join(f"{d[:3]} {h or 'unknown'}" for d, h in r["hours"].items()))


def feature(row):
    return {"type": "Feature", "properties": row,
            "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args = arguments(argv)
        item = resource(fetch(URL), datetime.now(timezone(timedelta(hours=10))).year)
        url = API + "datastore_search?" + urlencode(dict(resource_id=item["id"], limit=1000))
        data = fetch(url)
        rows = parse(data, args)
        meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=item["last_modified"])
        meta.update(edition=item["name"], directory_count=data["total"], total_count=len(rows),
                    paging_finished=True, warning=NOTICE)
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

    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
