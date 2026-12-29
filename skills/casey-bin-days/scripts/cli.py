#!/usr/bin/env python3
"""Look up default City of Casey bin schedules by point or suburb."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "data.casey.vic.gov.au"
SLUG = "waste-collection-area"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{SLUG}"
URL = f"https://{HOST}/explore/dataset/{SLUG}/"
OWNER = "City of Casey"
NOTICE = ("Map zones only. Keep all matches. Week numbers are cycle labels. "
          "Address service, exact dates, holiday and disruption changes unknown.")
FIELDS = "suburb,postcode,ward,zonename,zonedesc,day"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--point", metavar="LON,LAT", help="WGS84 longitude,latitude in decimal degrees")
    group.add_argument("--suburb", help="exact suburb in the City of Casey")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.point is not None:
        try:
            lon, lat = map(float, args.point.split(","))
        except ValueError:
            p.error("expected a point as longitude,latitude")
        if not (145 < lon < 146 and -39 < lat < -37):
            p.error("provide a point near Casey in longitude,latitude order")
        args.where = f"intersects(geo_shape,geom'POINT({lon} {lat})')"
    else:
        args.suburb = " ".join(args.suburb.split()).title()
        if not re.fullmatch(r"[A-Za-z][A-Za-z -]{1,60}", args.suburb):
            p.error("expected a suburb name")
        args.where = f'suburb="{args.suburb}"'
    return args


def schedules(data, suburb):
    total, rows = data["total_count"], data["results"]
    if type(total) is not int or not isinstance(rows, list) or len(rows) != total:
        raise ValueError("incomplete collection areas")
    groups = {}
    for row in rows:
        place, postcode, ward, zone, desc, day = (row[k] for k in FIELDS.split(","))
        if any(not isinstance(v, str) or not v.strip() or "\ufffd" in v for v in (place, ward, postcode, zone, desc, day)):
            raise ValueError("missing area or schedule field")
        if (suburb and place != suburb) or not re.fullmatch("[0-9]{4}", postcode):
            raise ValueError("unexpected suburb or postcode")
        if day not in DAYS or not re.fullmatch(day + "_[12][AB]", zone):
            raise ValueError("changed zone or weekday")
        weeks = re.fullmatch(day + r": Recycling Week ([12]); Garden\(FOGO\) Week ([12]); Glass Week ([1-4])", desc)
        if not weeks:
            raise ValueError("changed collection labels")
        key = (place, postcode, zone)
        record = groups.setdefault(key, dict(suburb=place, postcode=postcode, zone=zone, weekday=day,
                                             schedule=desc, recycling_week=weeks[1], fogo_week=weeks[2],
                                             glass_week=weeks[3], wards=[], polygons=0))
        if record["schedule"] != desc:
            raise ValueError("conflicting descriptions for collection zone")
        if ward not in record["wards"]:
            record["wards"].append(ward)
            record["wards"].sort()
        record["polygons"] += 1
    return sorted(groups.values(), key=lambda r: (r["suburb"], DAYS.index(r["weekday"]), r["zone"]))


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=300_000, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def lookup(args):
    catalogue = fetch(API)
    info = catalogue["metas"]["default"]
    if catalogue["dataset_id"] != SLUG or info["license"] != "CC BY 3":
        raise ValueError("changed collection dataset or terms")
    stamp = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("undated or future collection layer")
    query = urlencode(dict(select=FIELDS, where=args.where, limit=100))
    data = fetch(API + "/records?" + query)
    rows = schedules(data, args.suburb)
    meta = provenance(URL, OWNER, licence="CC BY 3", latest_data=stamp.isoformat())
    meta.update(total_count=len(rows), matched_polygons=data["total_count"], returned=len(rows),
                paging_finished=True, multiple_schedules=len(rows) > 1, warning=NOTICE, timezone="Australia/Melbourne")
    if datetime.now(timezone.utc) - stamp > timedelta(days=60):
        meta["warning"] += " Collection layer processed over 60 days ago."
    if not rows:
        meta["warning"] += " No matching collection area listed. Service unknown."
    return rows, meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | processed {meta['latest_data']}")
    print(f"{meta['warning']}\nAll {len(rows)} schedules from {meta['matched_polygons']} mapped areas | Australia/Melbourne")
    for r in rows:
        print(f"{r['suburb']} {r['postcode']} | {r['zone']} | {r['schedule']} | wards {', '.join(r['wards'])}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid collection layer: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
