#!/usr/bin/env python3
"""Locate ACT Government public trees by suburb, location, genus, map box or asset ID."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services1.arcgis.com"
URL = ("https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/"
       "ACTGOV_Tree_Assets/FeatureServer/0")
OWNER = "Australian Capital Territory"
TERMS = "https://www.actmapi.act.gov.au/terms-and-conditions"
CREDIT = "ACTGOV Tree Assets from ACTmapi © Australian Capital Territory. Filtered and reformatted."
NOTICE = ("Selected ACT tree assets. Current presence, condition and legal protection unknown. "
          "Blank locations, operational states and botanical details mean unknown.")
FIELDS = ("OBJECTID", "ASSET_ID", "ASSET_SUB_TYPE", "SUBURB", "LOCATION", "OPERATIONAL_STATE",
          "BOTANICAL_NAME", "GENUS", "SPECIES", "NATIVE_OR_EXOTIC", "LAST_EDITED_DATE")
DETAILS = ("ADDRESS", "OWNERSHIP", "MAINTAINED_BY", "REGISTERED_TREE", "HERITAGE_LISTED")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def age_warning(age):
    if age > 366:
        return " Stale: Layer edit over 366 days old. Current status unknown."
    return ""


def plain(text, *, location=False):
    """Keep punctuation for the location query and fold it for comparisons."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "'" if location else "",
                  html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-" if location else " ", text).casefold().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", help="whole suburb name")
    p.add_argument("--location", help="part of street or park location")
    p.add_argument("--genus", help="exact genus such as Eucalyptus")
    p.add_argument("--asset", help="whole tree asset ID such as TREE72")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        p.error("limit must be 1–100 and offset nonnegative")
    if not any((args.suburb, args.location, args.genus, args.asset, args.bbox)):
        p.error("provide a suburb, location, genus, asset ID or map box")
    patterns = {
        "suburb": r"[A-Z0-9][A-Z0-9 '().-]{0,99}",
        "location": r"[A-Z0-9][A-Z0-9 '().,/&-]{0,149}",
        "genus": r"[A-Z0-9][A-Z0-9 '.,?_/-]{0,199}",
        "asset": r"[A-Z0-9][A-Z0-9 -]{0,49}",
    }
    for key, pattern in patterns.items():
        value = getattr(args, key)
        if value is not None:
            value = plain(value, location=key == "location").upper()
            if key == "location" and value.startswith("'"):
                value = value.strip("'").strip()
            if key == "asset":
                value = re.sub(r"^TREE (?=[0-9])", "TREE", value)
            if key == "suburb":
                value = {"OCONNOR": "O'CONNOR", "OMALLEY": "O'MALLEY"}.get(value, value)
            if not re.fullmatch(pattern, value):
                p.error(f"invalid {key} filter")
            setattr(args, key, value)
    return args


def location_clause(quoted):
    # The inventory contains both OKEEFE and O'KEEFE. Keep both in the
    # upstream count, using ArcGIS LIKE character sets for separators.
    literal = quoted.replace("''", "")
    term = " ".join(literal.replace("-", " ").split())
    variants = [term]
    for match in re.finditer(r"\b[ADO](?=[A-Z])", term):
        variants.append(term[:match.end()] + "[''’]" + term[match.end():])
    if " -" in literal or "- " in literal:
        variants.append(literal.replace("-", " "))
    patterns = [v.replace(" ", "[ ‐‑‒–—―−-]") for v in variants]
    # Keep the SQL-escaped original for quoted names and intersections
    # containing multiple apostrophes, e.g. O'Reilly Place,O'Reilly Street.
    if "''" in quoted:
        patterns.append(quoted)
    return "(" + " OR ".join(f"UPPER(LOCATION) LIKE '%{v}%'" for v in patterns) + ")"


def filters(args):
    clauses, query = [], {}
    for field, term in (("SUBURB", args.suburb), ("GENUS", args.genus), ("ASSET_ID", args.asset),
                        ("LOCATION", args.location)):
        if term:
            safe = term.replace("'", "''")
            clauses.append(location_clause(safe) if field == "LOCATION" else f"UPPER({field}) = '{safe}'")
    if args.bbox:
        query.update(geometry=",".join(map(str, args.bbox)), geometryType="esriGeometryEnvelope",
                     inSR=4326, spatialRel="esriSpatialRelIntersects")
    return dict(where=" AND ".join(clauses) or "1=1", **query)


def instant(ms):
    if type(ms) is not int or ms <= 0:
        raise ValueError("invalid edit timestamp")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def record(feature, stamp):
    attrs = feature["attributes"]
    item = {}
    for key in FIELDS + DETAILS:
        value = attrs.get(key) if key in DETAILS else attrs[key]
        if key == "OBJECTID":
            if type(value) is not int or value <= 0:
                raise ValueError("invalid object ID")
        elif key == "LAST_EDITED_DATE":
            edited = instant(value)
            if edited > stamp:
                raise ValueError("record newer than layer")
            value = edited.isoformat()
        elif key not in ("ASSET_ID", "ASSET_SUB_TYPE") and (
                value is None or (isinstance(value, str) and not value.strip())):
            value = None
        elif not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"invalid {key}")
        item[key.lower()] = value
    lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
    if not (148 < lon < 150 and -36.2 < lat < -34.9):
        raise ValueError("invalid ACT point")
    return dict(item, longitude=lon, latitude=lat)


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)

    def target(value):
        parts = urlsplit(value)
        query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
        port = 443 if parts.port is None else parts.port
        return parts.scheme, parts.hostname, port, unquote(parts.path).rstrip("/"), query

    if target(final) != target(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and any(k in data for k in ("next", "nextPage", "nextRecord", "resultPaginationToken")):
        raise ValueError("Unexpected ArcGIS continuation")
    return data


# ArcGIS omits fields and spatial metadata on these empty feature sets.
def verify_empty(data):
    if (data != {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
                 "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
            or data["uniqueIdField"]["isSystemMaintained"] is not True):
        raise ValueError("Unrecognised empty feature set")


def fetch(path="", **params):
    url = URL + path + "?" + urlencode(dict(f="json", **params))
    data = fetch_json(url, timeout=15, allowed_hosts=[HOST], max_bytes=1000000)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("ArcGIS error or truncated response")
    return data


def lookup(args):
    stamp = instant(fetch()["editingInfo"]["dataLastEditDate"])
    age = datetime.now(timezone.utc) - stamp
    if age < timedelta(0):
        raise ValueError("future layer edit date")
    query = filters(args)
    response = fetch("/query", returnCountOnly="true", **query)
    count = response["count"]
    if type(count) is not int or count < 0 or response.get("exceededTransferLimit", False) is not False:
        raise ValueError("invalid or partial count")
    if args.offset and args.offset >= count:
        raise InvalidInput(f"offset outside {count} candidates")
    end = min(count, args.offset + args.limit)
    data = fetch("/query", **query, outFields=",".join(FIELDS + DETAILS), outSR=4326, orderByFields="OBJECTID ASC",
                 resultOffset=args.offset, resultRecordCount=args.limit)
    if not count:
        if set(response) != {"count"}:
            raise ValueError("Unrecognised zero tree count")
        verify_empty(data)
    rows = data["features"]
    if (not isinstance(rows, list) or len(rows) != end - args.offset
            or (rows and data["spatialReference"]["wkid"] != 4326)
            or data.get("exceededTransferLimit", False) is not (end < count)):
        raise ValueError("incomplete or inconsistent tree page")
    page, reasons, assets = [], {}, set()
    damaged = False
    previous = 0
    for position, row in enumerate(rows, args.offset + 1):
        attrs = row.get("attributes") if isinstance(row, dict) else None
        oid = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
        if type(oid) is not int or oid <= 0:
            asset = attrs.get("ASSET_ID") if isinstance(attrs, dict) else None
            label = f"row {position}"
            if isinstance(asset, str) and asset.strip() and "\ufffd" not in asset:
                label += f" ({asset})"
            reasons[label] = "invalid OBJECTID"
            damaged = True
            continue
        if oid <= previous:
            raise ValueError("duplicate or misordered tree IDs")
        previous = oid
        asset = attrs.get("ASSET_ID")
        if not isinstance(asset, str) or not asset.strip() or "\ufffd" in asset:
            reasons[f"OBJECTID {oid}"] = "invalid ASSET_ID"
            damaged = True
            continue
        if asset in assets:
            raise ValueError("duplicate tree asset ID")
        assets.add(asset)
        try:
            r = record(row, stamp)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            reasons[asset] = str(exc) if isinstance(exc, ValueError) else "unreadable attributes or geometry"
            damaged = True
            continue
        for key, value in (("suburb", args.suburb), ("genus", args.genus), ("asset_id", args.asset)):
            if value and plain(r[key]) != plain(value):
                raise ValueError("tree outside requested selection")
        if args.location and plain(args.location) not in plain(r["location"]):
            raise ValueError("location mismatch")
        if args.bbox:
            w, s, e, n = args.bbox
            if not w <= r["longitude"] <= e or not s <= r["latitude"] <= n:
                reasons[asset] = "outside map box"
                continue
        page.append(r)
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat())
    meta.update(total_count=count, offset=args.offset, returned=len(page),
                next_offset=end if end < count else None, paging_finished=end == count,
                count_scope="ArcGIS candidates" if args.bbox else "matches",
                skipped=list(reasons), skipped_count=len(reasons), skip_reasons=reasons,
                unreadable_records=damaged, partial=len(page) < count,
                warning=NOTICE + age_warning(age.total_seconds() / 86400) + (" Map totals and offsets count candidates. Points outside the box are skipped."
                                  if args.bbox else ""), attribution=CREDIT, terms_and_disclaimer=TERMS)
    if args.format == "geojson":
        page = [dict(type="Feature", properties=a, geometry=dict(type="Point",
                coordinates=[a["longitude"], a["latitude"]])) for a in page]
    return page, meta


def display(rows, meta):
    print(f"{CREDIT}\n{URL}\nTerms and disclaimer: {TERMS}")
    print(f"Retrieved {meta['retrieved_at']} | layer edited {meta['latest_data']}\n{meta['warning']}")
    print(f"{len(rows)} of {meta['total_count']} {meta['count_scope']} | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    if meta["skipped_count"]:
        print(f"Skipped {meta['skipped_count']} candidates")
    for asset, reason in meta["skip_reasons"].items():
        print("Partial, skipped", asset, reason)
    for r in rows:
        print(f"{r['asset_id']} | {r['asset_sub_type']} | {r['botanical_name'] or 'unknown'}"
              f" | {r['native_or_exotic'] or 'unknown'} | {r['operational_state'] or 'unknown'}")
        print(f"  {r['address'] or 'unknown address'} | asset owner {r['ownership'] or 'unknown'}"
              f" | maintained by {r['maintained_by'] or 'unknown'}")
        print(f"  Register labels: {r['registered_tree'] or 'unknown'} | {r['heritage_listed'] or 'unknown'}")
        print(f"  {r['location'] or 'unknown'} | {r['suburb'] or 'unknown'}"
              f" | {r['longitude']}, {r['latitude']} (lon, lat) | edited {r['last_edited_date']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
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
    if not rows and not meta["total_count"]:
        meta["warning"] += " No matching trees listed. Other trees may be present."
    elif not rows:
        code = 6 if meta["unreadable_records"] else 2
        message = ("No verifiable trees on this damaged page." if code == 6 else
                   "No points inside the map box on this page.")
        if machine:
            print(json.dumps(error_envelope(code, message, meta)))
        else:
            display(rows, meta)
            print(message, file=sys.stderr)
        return code
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
