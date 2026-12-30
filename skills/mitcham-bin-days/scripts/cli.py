#!/usr/bin/env python3
"""Read City of Mitcham collection labels for a WGS84 point, tested locally."""
import argparse
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch


HOST = "services6.arcgis.com"
URL = "https://services6.arcgis.com/UphqjK3yJGEvvlyt/arcgis/rest/services/Waste_Collection_Areas/FeatureServer/0"
ITEM = "0fa42d0a4fd743ea95b39b1288fdeb1e"
OWNER = "City of Mitcham"
GUIDE = "https://www.mitchamcouncil.sa.gov.au/our-services/bins%2C-waste-and-recycling/about-your-bins"
MAP = "https://www.arcgis.com/home/item.html?id=0944b2e653704dddb92e22f91d0afbde"
FIELDS = ("OBJECTID,AREA_NAME,DOMESTIC_W,RECYCLING,GREEN_WAST,COUNCIL_NA,"
          "COMMERICAL,HARD_RUBBI,HARD_RUBBISH_LINK")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
NOTICE = ("Regular collection labels only, Adelaide local time. No specific dates or service guarantee. "
          "Check Council calendars for holiday changes and disruptions. Week labels alone cannot date a pickup.")


def age_warning(days):
    return " The collection map is over 366 days old. Check for updates." if days > 366 else ""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def read_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000,
        accept="application/json,*/*", expect_json=True)
    expected, actual = urlsplit(url), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    return json.loads(body.decode("utf-8"))


def get(path="", **params):
    url = URL + path + "?" + urlencode(params)
    data = read_json(url)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if (not isinstance(data, dict) or "error" in data or "next" in data
            or data.get("exceededTransferLimit", False) is not False):
        raise ValueError("ArcGIS error or incomplete response")
    return data


def ring_relation(ring, x, y):
    """Even-odd crossings with a separate edge result, including vertices."""
    if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
        raise ValueError("incomplete polygon ring")
    for p in ring:
        if (not isinstance(p, list) or len(p) != 2 or not 138 < p[0] < 139 or not -36 < p[1] < -34):
            raise ValueError("invalid Mitcham coordinates")
    if len(set(map(tuple, ring))) < 3:
        raise ValueError("degenerate polygon")
    inside = edge = False
    for (a, b), (c, d) in zip(ring, ring[1:]):
        dx, dy = c - a, d - b
        if not dx and not dy:
            continue
        t = min(1, max(0, ((x-a)*dx + (y-b)*dy) / (dx*dx + dy*dy)))
        if math.hypot(x - (a + t*dx), y - (b + t*dy)) <= 1e-8:
            edge = True
        if (b > y) != (d > y) and x < a + (y-b)*dx/dy:
            inside = not inside
    return "edge" if edge else "inside" if inside else "outside"


def relation(geometry, x, y):
    if geometry["type"] != "Polygon" or not geometry["coordinates"]:
        raise ValueError("unexpected collection geometry")
    shell, *holes = [ring_relation(r, x, y) for r in geometry["coordinates"]]
    if "edge" in [shell, *holes]:
        return "edge"
    return "inside" if shell == "inside" and "inside" not in holes else "outside"


def labels(props):
    day = props["DOMESTIC_W"]
    if props["COUNCIL_NA"] != OWNER or day not in DAYS or props["AREA_NAME"] != day:
        raise ValueError("unverified area or weekday")
    result = dict(area=props["AREA_NAME"], domestic=day)
    for field, key in (("RECYCLING", "recycling"), ("GREEN_WAST", "green_waste")):
        label = props.get(field)
        result[key] = label if isinstance(label, str) and re.fullmatch(f"Alternate {day}s Week [12]", label) else None
    for field, key in (("COMMERICAL", "commercial_waste"), ("HARD_RUBBI", "hard_rubbish")):
        value = props.get(field)
        result[key] = value.strip() if isinstance(value, str) and value.strip() else None
    link = props.get("HARD_RUBBISH_LINK")
    result["hard_rubbish_link"] = link if isinstance(link, str) and re.fullmatch(
        r"https://www\.mitchamcouncil\.sa\.gov\.au/our-services/[a-zA-Z0-9,/%_-]+", link) else None
    return result


def select(data, ids, point):
    if (data["type"] != "FeatureCollection"
            or data["crs"] != {"type": "name", "properties": {"name": "EPSG:4326"}}
            or not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids)
            or not isinstance(data["features"], list) or len(set(ids)) != len(ids)
            or len(data["features"]) != len(ids)):
        raise ValueError("missing, duplicated or misreferenced collection areas")
    # Account for unreadable features by elimination, never by assuming row order.
    remaining = set(ids)
    rows, skipped, unknown = [], [], []
    for feature in data["features"]:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties")
        identifiers = (feature.get("id"), props.get("OBJECTID") if isinstance(props, dict) else None)
        if any(type(i) is float for i in identifiers):
            raise ValueError("non-integer collection area ID")
        # Either ID can account for a feature. Both must agree to use its labels.
        claims = [i for i in identifiers if type(i) is int]
        if not claims:
            continue
        ident = claims[0]
        if ident not in remaining or claims[-1] != ident:
            raise ValueError("duplicated or misreferenced collection area")
        remaining.remove(ident)
        if feature.get("type") != "Feature" or len(claims) != 2:
            skipped.append(ident)
            continue
        try:
            where = relation(feature["geometry"], *point)
            values = labels(props)
        except (KeyError, TypeError, ValueError):
            skipped.append(ident)
            continue
        if where == "outside":
            continue
        for key, value in values.items():
            if value is None:
                unknown.append(f"area {ident} {key}")
        rows.append(dict(object_id=ident, on_boundary=where == "edge", **values))
    return rows, skipped + sorted(remaining), unknown


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--point", nargs=2, type=float, required=True, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="No open licence identified")
    try:
        args = parser.parse_args(argv)
        x, y = args.point
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            raise ValueError("Expected finite WGS84 longitude then latitude")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        layer = get(f="json")
        if (layer["serviceItemId"] != ITEM or layer["name"] != "Waste Areas"
                or layer["geometryType"] != "esriGeometryPolygon"):
            raise ValueError("wrong waste area layer")
        ms = layer["editingInfo"]["dataLastEditDate"]
        if type(ms) is not int:
            raise ValueError("missing layer revision")
        stamp = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
        if stamp > datetime.now(timezone.utc):
            raise ValueError("stale or future layer edit date")
        index = get("/query", f="json", where="1=1", returnIdsOnly="true")
        ids = index["objectIds"]
        if index.get("objectIdFieldName") != "OBJECTID":
            raise ValueError("unexpected collection area ID field")
        data = get("/query", f="geojson", where="1=1", outFields=FIELDS, outSR=4326)
        if not ids and (index.keys() - {"objectIds", "objectIdFieldName", "serverGens", "exceededTransferLimit"}
                        or data.keys() - {"type", "crs", "features", "exceededTransferLimit"}):
            raise ValueError("unrecognised empty collection area response")
        rows, skipped, unknown = select(data, ids, args.point)
        meta.update(latest_data=stamp.isoformat(), retrieved_at=provenance(URL, OWNER)["retrieved_at"],
                    total=len(ids), returned=len(rows), paging_complete=True, partial=bool(skipped or unknown),
                    skipped_count=len(skipped), skipped_ids=skipped, unknown=unknown,
                    ambiguous=len(rows) > 1 or any(r["on_boundary"] for r in rows),
                    council_map=MAP, calendars=GUIDE, timezone="Australia/Adelaide", scope=NOTICE + age_warning((datetime.now(timezone.utc) - stamp).days))
        if not ids:
            meta["scope"] += " No collection areas listed. Service unknown."
        elif not rows:
            return error_envelope(6 if skipped else 2, "No verified collection zone at this point.", meta)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              "Cannot access collection map", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify waste areas: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc))
    elif "error" in doc:
        print(doc["error"]["message"], URL, m.get("skipped_ids", []), file=sys.stderr)
    else:
        print(OWNER, URL, "edited", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "mapped areas.", m["scope"], GUIDE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "IDs", m["skipped_ids"], "unknown fields", m["unknown"])
        if m["ambiguous"]:
            print("Ambiguous boundary or overlap. Report every candidate.")
        for row in doc["results"]:
            print("Area", row["object_id"], "| domestic", row["domestic"],
                  "| recycling", row["recycling"] or "unknown", "| green waste", row["green_waste"] or "unknown")
            print("Commercial waste:", row["commercial_waste"] or "unknown")
            print("Hard rubbish:", row["hard_rubbish"] or "unknown", row["hard_rubbish_link"] or "")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
