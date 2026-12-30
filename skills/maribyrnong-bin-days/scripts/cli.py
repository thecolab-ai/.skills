#!/usr/bin/env python3
"""Look up default City of Maribyrnong bin schedules by point or zone."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services2.arcgis.com"
URL = ("https://services2.arcgis.com/PovBcp8J7VQYyDEI/arcgis/rest/services/"
       "WASTE_COLLECTIONZONE_PLY/FeatureServer/0")
OWNER = "City of Maribyrnong"
CALENDAR = "https://www.maribyrnong.vic.gov.au/Residents/Bins-and-recycling/Bin-Calendars"
NOTICE = ("Indicative zones and default schedules for registered properties. Service at an address, "
          "specific dates and holiday or disruption changes unknown. Keep all boundary matches.")
FIELDS = ("OBJECTID", "CollectionZone_Ref", "CollectionDay_Garbage", "CollectionDay_Recycling",
          "CollectionDay_GreenWaste")
FREQUENCIES = {"garbage_frequency_days": "Generalwaste_Frequency",
               "recycling_frequency_days": "Recycle_Frequency",
               "green_waste_frequency_days": "GreenWaste_Frequency"}


QUOTES = "\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07"


def folded(text):
    text = unicodedata.normalize("NFKD", html.unescape(str(text or "")))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return text.casefold()


def plain(text):
    """Compare schedule labels without changing their source wording."""
    text = re.sub(f"[{QUOTES}]", "", folded(text))
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).split())


def zone_reference(value):
    # Strip surrounding quotes only. A dash may separate the label from the number.
    label = re.sub(f"^[{QUOTES}]+|[{QUOTES}]+$", "", folded(value).strip()).strip()
    match = re.fullmatch(r"(?:zone(?:\s+|[-\u2010-\u2015]\s*|\s+[-\u2010-\u2015]\s+))?0*([1-9]|10)", label)
    if not match:
        raise argparse.ArgumentTypeError("expected a collection zone from 1 to 10")
    return match[1]


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--point", metavar="LON,LAT", help="WGS84 longitude,latitude in decimal degrees")
    group.add_argument("--zone", type=zone_reference, metavar="1..10", help="collection zone reference")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.point is not None:
        try:
            lon, lat = map(float, args.point.split(","))
        except ValueError:
            p.error("expected a point as longitude,latitude")
        if not (144 < lon < 146 and -39 < lat < -37):
            p.error("provide a point near Maribyrnong in longitude,latitude order")
        args.point = f"{lon},{lat}"
    return args


def record(feature):
    attrs = feature["attributes"]
    oid, zone, garbage, recycling, green = (attrs[key] for key in FIELDS)
    if type(oid) is not int or oid <= 0 or not re.fullmatch(r"[1-9]|10", zone):
        raise ValueError("invalid zone or object ID")
    day = plain(garbage)
    if (day not in ("monday", "tuesday", "wednesday", "thursday", "friday")
            or plain(recycling) not in (f"{day} blue zone", f"{day} green zone")
            or plain(green) not in (f"{day} week 1", f"{day} week 2")):
        raise ValueError("missing or changed collection label")
    frequencies = {name: attrs.get(field) for name, field in FREQUENCIES.items()}
    if any(n is not None and (type(n) is not int or n <= 0) for n in frequencies.values()):
        raise ValueError("invalid collection frequency")
    return dict(zone=zone, garbage=garbage, recycling=recycling, green_waste=green, **frequencies)


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        timeout=15, allowed_hosts=[HOST], max_bytes=1000000,
    )
    if final != url:
        raise ValueError("Unexpected redirect from ArcGIS")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and data.keys() & {"next", "nextPage", "resultPaginationToken"}:
        raise ValueError("Unexpected pagination")
    return data


def fetch(path="", **params):
    url = URL + path + "?" + urlencode(dict(f="json", **params))
    data = fetch_json(url)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated response")
    return data


def lookup(args):
    ms = fetch()["editingInfo"]["dataLastEditDate"]
    if type(ms) is not int:
        raise ValueError("invalid data edit time")
    stamp = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
    age = datetime.now(timezone.utc) - stamp
    if age < timedelta(0):
        raise ValueError("future layer edit date")
    if args.point:
        query = dict(geometry=args.point, geometryType="esriGeometryPoint", inSR=4326,
                     spatialRel="esriSpatialRelIntersects")
    else:
        query = dict(where=f"CollectionZone_Ref='{args.zone}'")
    totals = fetch("/query", returnCountOnly="true", **query)
    count = totals["count"]
    if type(count) is not int or not 0 <= count <= 10:
        raise ValueError("unexpected number of zones")
    page = fetch("/query", outFields=",".join((*FIELDS, *FREQUENCIES.values())), returnGeometry="false", **query)
    if count == 0:
        # Both the minimal and the annotated reply require a separate exact zero count.
        annotated = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "", "features": [],
                     "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}}
        if totals != {"count": 0} or page not in ({"features": []}, annotated):
            raise ValueError("Unverified empty collection map")
    rows = page["features"]
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("incomplete zone results")
    if "count" in page and (type(page["count"]) is not int or page["count"] != count):
        raise ValueError("inconsistent zone count")
    results, skipped = [], []
    ids, zones = set(), set()
    for position, row in enumerate(rows, 1):
        attrs = row.get("attributes") if isinstance(row, dict) else None
        attrs = attrs if isinstance(attrs, dict) else {}
        oid, zone = attrs.get("OBJECTID"), attrs.get("CollectionZone_Ref")
        label = f"row {position}"
        if type(oid) is int:
            if oid in ids:
                raise ValueError("duplicate object ID")
            ids.add(oid)
            label = f"OBJECTID {oid}"
        if isinstance(zone, str) and re.fullmatch(r"[1-9]|10", zone):
            if zone in zones or (args.zone and zone != args.zone):
                raise ValueError("duplicate or mismatched zones")
            zones.add(zone)
            label = f"zone {zone} ({label})"
        try:
            results.append(record(row))
        except (ValueError, KeyError, TypeError):
            skipped.append(label)
    if skipped and not results:
        raise ValueError(f"Skipped {len(skipped)} unreadable schedule(s) for " + ", ".join(skipped))
    results.sort(key=lambda r: int(r["zone"]))
    meta = provenance(URL, OWNER, licence="General information only, no open licence stated",
                      latest_data=stamp.isoformat())
    meta.update(total_count=count, paging_finished=True, ambiguous=count > 1, calendar=CALENDAR,
                warning=("Layer over 366 days old. " if age > timedelta(days=366) else "") + NOTICE, timezone="Australia/Melbourne")
    meta.update(returned=len(results), skipped_count=len(skipped), skipped=skipped)
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} unreadable schedule(s) for " + ", ".join(skipped) + "."
    if not count:
        meta["warning"] += " None listed. Collection service unknown."
    return results, meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | layer edited {meta['latest_data']}")
    print(f"{meta['warning']}\n{CALENDAR}\n{len(rows)} of {meta['total_count']} matching zones | Australia/Melbourne")
    for r in rows:
        labels = [f"Zone {r['zone']}"]
        for key in ("garbage", "recycling", "green_waste"):
            days = r[key + "_frequency_days"]
            frequency = f"every {days} days" if days else "frequency unknown"
            labels.append(f"{key.replace('_', ' ')} {r[key]} ({frequency})")
        print(" | ".join(labels))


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
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid inventory: "}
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
