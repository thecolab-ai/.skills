#!/usr/bin/env python3
"""Read South Australian mineral and opal exploration licences from SARIG."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "services.sarig.sa.gov.au"
ROOT = "https://services.sarig.sa.gov.au/vector/mineral_tenements/wfs"
LAYER = "mineral_and_or_opal_exploration_licence"
OWNER = "Department for Energy and Mining, Government of South Australia"
LICENCE = "Government of South Australia copyright. Attribution required, restrictions apply."
TITLE = "Exploration licences (mineral/opal)"
FIELDS = ("tenement_type,tenement_number,tenement_label,tenement_status,location,tenement_start_date,"
          "tenement_expiry_date,renewal_application_date,area_legal,area_unit,commodities_sought,wkb_geometry")
WARNING = ("Mapped records only. Currency, legal validity and access rights unknown. "
           "Commodities sought do not establish deposits. No layer update date supplied.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def request(args):
    params = dict(service="WFS", version="2.0.0", request="GetFeature",
                  typeNames="mineral_tenements:" + LAYER, outputFormat="application/json",
                  srsName="EPSG:4326", count=51, propertyName=FIELDS)
    if args.el is not None:
        if not re.fullmatch(r"[1-9][0-9]{0,7}", args.el):
            raise Invalid("Use the numeric part of an EL number, e.g. --el 7127")
        params["CQL_FILTER"] = "tenement_number=" + args.el
    else:
        params["bbox"] = ",".join(map(str, args.bbox)) + ",EPSG:4326"
    return ROOT + "?" + urlencode(params)


def valid_polygon(polygon):
    if not isinstance(polygon, list) or not polygon:
        return False
    for ring in polygon:
        if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
            return False
        for p in ring:
            if (not isinstance(p, list) or len(p) != 2 or not all(type(v) in (float, int) for v in p)
                    or not (128 < p[0] < 142 and -39 < p[1] < -25)):
                return False
    return True


def overlaps(geom, bbox):
    west, south, east, north = bbox
    lon, lat = zip(*(point for polygon in geom["coordinates"] for point in polygon[0]))
    return min(lon) <= east and max(lon) >= west and min(lat) <= north and max(lat) >= south


def record(feature, el, today):
    p = feature["properties"]
    number = p["tenement_number"]
    if (type(number) is not int or number < 1 or p["tenement_label"] != f"EL {number}"
            or p["tenement_type"] != "EL" or el and str(number) != el):
        raise ValueError("Unexpected licence number or type")
    row = {"el": number, "licence": p["tenement_label"]}
    unknown = []
    for field in ("tenement_status", "location", "commodities_sought", "area_unit"):
        value = p.get(field)
        row[field] = value if isinstance(value, str) and value.strip() else None
        if row[field] is None:
            unknown.append(field)
    area = p.get("area_legal")
    if type(area) not in (int, float) or not math.isfinite(area) or area < 0 or not row["area_unit"]:
        area = None
        unknown.append("area_legal")
    row["area_legal"] = area
    for field in ("tenement_start_date", "tenement_expiry_date", "renewal_application_date"):
        value = p.get(field)
        try:
            row[field] = date.fromisoformat(value.removesuffix("Z")).isoformat()
        except (ValueError, AttributeError):
            row[field] = None
            if field not in p or value is not None or field != "renewal_application_date":
                unknown.append(field)
    expiry = row["tenement_expiry_date"]
    row["expiry_date_passed"] = expiry < today.isoformat() if expiry else None
    geom = feature.get("geometry")
    coords = geom.get("coordinates") if isinstance(geom, dict) else None
    if (not isinstance(coords, list) or not coords or geom.get("type") != "MultiPolygon"
            or not all(valid_polygon(polygon) for polygon in coords)):
        geom = None
        unknown.append("geometry")
    row.update(unknown=unknown, geometry=geom)
    return row


def parse(data, url, args, now):
    total = data["numberMatched"]
    features = data["features"]
    if (data["type"] != "FeatureCollection" or type(total) is not int or total < 0
            or data["totalFeatures"] != total or not isinstance(features, list)
            or data["numberReturned"] != len(features)):
        raise ValueError("Unexpected SARIG response or counts")
    stamp = datetime.fromisoformat(data["timeStamp"].replace("Z", "+00:00"))
    if stamp > now + timedelta(minutes=5):
        raise ValueError("Future SARIG response")
    if total > 50:
        raise Invalid(f"{total} matches. Narrow the box to at most 50 licences.")
    if total != len(features):
        raise ValueError("Incomplete SARIG response")
    if not total:
        raise Invalid("No matching exploration licence in this layer. Check number or map area.")
    if data["crs"]["properties"]["name"] != "urn:ogc:def:crs:EPSG::4326":
        raise ValueError("Expected WGS84 geometry")
    today = now.astimezone(ZoneInfo("Australia/Adelaide")).date()
    rows, skipped, seen = [], [], set()
    for n, feature in enumerate(features, 1):
        try:
            row = record(feature, args.el, today)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            skipped.append(f"feature {n}: invalid licence record")
            continue
        if args.bbox and row["geometry"] and not overlaps(row["geometry"], args.bbox):
            raise ValueError("Returned geometry is outside requested extent")
        if row["el"] in seen:
            raise ValueError("Duplicate licence in map response")
        seen.add(row["el"])
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable licence records")
    meta = provenance(url, OWNER, licence=LICENCE)
    meta.update(layer=TITLE, total=total, returned=len(rows), paging_complete=True,
                service_timestamp=stamp.isoformat(), expiry_checked_adelaide=today.isoformat(),
                warning=WARNING, partial=bool(skipped or any(row["unknown"] for row in rows)),
                skipped_count=len(skipped), skipped=skipped)
    if now - stamp > timedelta(days=1):
        meta["warning"] += " Stale service response over a day old."
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", geometry=r.pop("geometry"), properties=r)
                                 for r in rows], meta)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--el", help="Exact EL number without prefix")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if (args.el is None) == (args.bbox is None):
            raise Invalid("Use either --el NUMBER or --bbox minLon,minLat,maxLon,maxLat")
        url = request(args)
        data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=14, max_bytes=8_000_000)
        return parse(data, url, args, datetime.now(timezone.utc))
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Adelaide time zone data"
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"SARIG network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"Cannot verify SARIG licences: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(TITLE, m["returned"], "of", m["total"], "checked", m["expiry_checked_adelaide"], "Adelaide")
        print(m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(("{licence} | {tenement_status} | {location} | {area_legal} {area_unit} | "
                   "sought {commodities_sought} | start {tenement_start_date} | expiry {tenement_expiry_date} | "
                   "renewal application {renewal_application_date}").format(
                       **{k: v if v is not None else "unknown" for k, v in row.items()}))
            if row["unknown"]:
                print("Unknown fields", ", ".join(row["unknown"]))
            if row["expiry_date_passed"]:
                print("Published expiry date has passed")
        print(OWNER, m["retrieved_at"], m["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
