#!/usr/bin/env python3
"""Read a page of City of Moreton Bay development application points."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://services-ap1.arcgis.com/152ojN3Ts9H3cdtl/ArcGIS/rest/services/MyStreet/FeatureServer/0"
PUBLISHER = "City of Moreton Bay"
LICENCE = "CC BY 4.0"
AEST = timezone(timedelta(hours=10))
LAYER_INFO = {"name": "Development Applications", "geometryType": "esriGeometryPoint"}
CORE_FIELDS = ("OBJECTID", "FORMATTED_APPLICATION_NUMBER", "DESCRIPTION", "TYPE_DESCRIPTION",
               "STATUS_DESCRIPTION", "LODGED_DATE", "ACCEPTED_DATE", "DECISION_DATE",
               "DECISION_TYPE_DESCRIPTION", "DA_TRACKER_URL")
OPTIONAL_FIELDS = ("DECISION_TYPE_CODE", "SA1_MAIN16", "SA2_MAIN16", "SA3_CODE16")
FIELDS = CORE_FIELDS + OPTIONAL_FIELDS
NOTE = "Weekly council map. Point locations only. Recent applications or changes may be missing."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Normalise pasted references and decision codes for comparison only."""
    text = re.sub("[\"'\u0060\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(text))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def application_number(text):
    ref = plain(text.replace("/", " ")).upper()
    modern = re.fullmatch(r"DA (20[0-9]{2}) ([0-9]{1,4})", ref)
    if modern:
        return f"DA/{modern[1]}/{modern[2]:0>4}"
    if re.fullmatch(r"DA [0-9]+ [0-9]{4} [A-Z][A-Z0-9]*(?: [0-9]+)?", ref):
        return ref.replace(" ", "/")
    raise argparse.ArgumentTypeError("Supply the full reference, e.g. DA/2026/0007 or DA/37251/2018/V4CHG/2")


def decision_code(text):
    code = plain(text).replace(" ", "").upper()
    if not re.fullmatch("[A-Z]{1,10}", code):
        raise argparse.ArgumentTypeError("Supply the council decision code, e.g. REFUSED or APPROVED")
    return code


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    add_spatial_arguments(parser)
    parser.add_argument("--application", type=application_number, help="exact DA reference, with or without a box")
    parser.add_argument("--decision", type=decision_code, help="exact council decision code, e.g. REFUSED")
    parser.add_argument("--limit", type=int, default=25, help="rows per page (1 to 100)")
    parser.add_argument("--offset", type=int, default=0, help="number of records to skip")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.bbox and not args.application:
        raise InputError("Supply --bbox in WGS84 longitude,latitude,longitude,latitude order or --application")
    if not 1 <= args.limit <= 100 or args.offset < 0:
        raise InputError("Use a limit of 1 to 100 and a non-negative offset")
    return args


def arcgis_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.username is not None or actual.fragment
            or actual.path not in (expected.path, expected.path + "/")
            or parse_qs(actual.query, keep_blank_values=True, strict_parsing=True)
            != parse_qs(expected.query, keep_blank_values=True, strict_parsing=True)):
        raise ValueError("Unexpected council redirect")
    return json.loads(body)


def request(url, f="json", **params):
    data = arcgis_json(url + "?" + urlencode(dict(f=f, **params)), timeout=10,
                       max_bytes=2_000_000, allowed_hosts={"services-ap1.arcgis.com"})
    if not isinstance(data, dict):
        raise ValueError("Unexpected council response")
    if "error" in data:
        error = data["error"]
        code = error.get("code") if isinstance(error, dict) else None
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
        raise ValueError(f"ArcGIS rejected the query ({code})")
    return data


def timestamp(value):
    if type(value) is not int:
        raise ValueError("Expected ArcGIS milliseconds")
    return datetime.fromtimestamp(value / 1000, timezone.utc)


def updated(layer, now):
    if any(key in layer and layer[key] != value for key, value in LAYER_INFO.items()):
        raise ValueError("Unexpected council layer")
    if layer["dateFieldsTimeReference"]["timeZone"] != "UTC":
        raise ValueError("Layer date reference changed")
    stamp = timestamp(layer["editingInfo"]["dataLastEditDate"])
    if now - stamp < timedelta(minutes=-5):
        raise ValueError(f"Weekly map is future dated ({stamp.isoformat()})")
    return stamp


def point(feature, bbox):
    if feature["type"] != "Feature" or feature["geometry"]["type"] != "Point":
        raise ValueError("Expected a mapped DA point")
    lon, lat = feature["geometry"]["coordinates"]
    west, south, east, north = bbox or (-180, -90, 180, 90)
    if (type(lon) not in (int, float) or type(lat) not in (int, float)
            or not west <= lon <= east or not south <= lat <= north):
        raise ValueError("Point outside requested box")
    attrs = feature["properties"]
    row = {field: attrs[field] for field in CORE_FIELDS}
    row.update((field, attrs.get(field)) for field in OPTIONAL_FIELDS)
    if type(row["OBJECTID"]) is not int or type(feature["id"]) is not int or row["OBJECTID"] != feature["id"]:
        raise ValueError("Invalid feature ID")
    for key, value in row.items():
        if key == "OBJECTID":
            continue
        if key in ("FORMATTED_APPLICATION_NUMBER", "LODGED_DATE") and not value:
            raise ValueError(f"Missing {key}")
        if value is not None:
            if key.endswith("_DATE"):
                row[key] = timestamp(value).astimezone(AEST).isoformat()
            elif not isinstance(value, str) or not value.strip():
                raise ValueError(f"Unexpected {key}")
    link = row["DA_TRACKER_URL"]
    if link and not re.fullmatch(r"https://www\.moretonbay\.qld\.gov\.au/Services/Building-Development/DA-Tracker/\d+", link):
        raise ValueError("Unexpected DA Tracker link")
    return dict(type="Feature", id=row["OBJECTID"], properties=row,
                geometry=dict(type="Point", coordinates=[lon, lat]))


def record_label(feature, position):
    label = f"row {position}"
    if isinstance(feature, dict):
        attrs = feature.get("properties")
        attrs = attrs if isinstance(attrs, dict) else {}
        oid = attrs.get("OBJECTID", feature.get("id"))
        if type(oid) is int:
            label += f" OBJECTID {oid}"
        number = attrs.get("FORMATTED_APPLICATION_NUMBER")
        if isinstance(number, str) and re.fullmatch(r"[A-Za-z0-9/.-]{1,60}", number):
            label += f" {number}"
    return label


def parse_points(features, args, matches):
    points, skipped, seen, missing = [], [], set(), set()
    for position, feature in enumerate(features, args.offset + 1):
        try:
            item = point(feature, args.bbox)
            if item["id"] in seen:
                raise ValueError("Duplicate record")
        except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
            skipped.append(f"{record_label(feature, position)} ({exc})")
            continue
        if any(item["properties"][field] != value for field, value in matches.items()):
            raise ValueError("Council page does not match the requested filters")
        missing.update(field for field in OPTIONAL_FIELDS if field not in feature["properties"])
        seen.add(item["id"])
        points.append(item)
    if not points:
        raise ValueError(f"No usable points. Skipped {len(skipped)}: " + ", ".join(skipped))
    return points, skipped, missing


def search(args):
    now = datetime.now(timezone.utc)
    layer = request(SOURCE)
    edited = updated(layer, now)
    stamp = edited.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    warning = ("Weekly map is over 14 days old. " if now - edited > timedelta(days=14) else "") + NOTE
    # Only canonical, allowlisted reference characters and decision codes reach SQL.
    matches = {}
    if args.application:
        matches["FORMATTED_APPLICATION_NUMBER"] = args.application
    if args.decision:
        matches["DECISION_TYPE_CODE"] = args.decision
    filters = {"where": " AND ".join(f"{key} = '{value}'" for key, value in matches.items()) or "1=1"}
    if args.bbox:
        filters.update(geometry=",".join(map(str, args.bbox)), inSR=4326,
                       geometryType="esriGeometryEnvelope", spatialRel="esriSpatialRelIntersects")
    url = SOURCE + "/query"
    summary = request(url, **filters, returnCountOnly="true")
    total = summary["count"]
    if type(total) is not int or total < 0 or summary.get("exceededTransferLimit", False) is not False:
        raise ValueError("Missing or invalid matching count")
    if not LAYER_INFO.keys() <= layer.keys():
        # A nonempty page also has to pass the DA field and point checks.
        if not total:
            raise ValueError("Cannot verify empty count with incomplete layer metadata")
        warning += " Incomplete layer metadata. Check the source before relying on these points."
    if args.offset and args.offset >= total:
        raise InputError(f"Offset outside {total} matching records")
    if total:
        points, skipped, missing, end = read_page(url, filters, args, total, matches)
        if missing:
            warning += " Council omitted fields on some records, shown as null: " + ", ".join(sorted(missing)) + "."
        if skipped:
            warning += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    else:
        if set(summary) != {"count"}:
            raise ValueError("Unverified empty council count")
        points, skipped, end = [], [], 0
        empty = "No applications mapped in this box." if not matches else "No mapped records match these filters."
        warning = f"{empty} Property history unknown. " + warning
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=stamp)
    meta.update(bbox=args.bbox, total=total, offset=args.offset, returned=len(points), warning=warning,
                skipped=len(skipped), skipped_records=skipped,
                next_offset=end if end < total else None, paging_complete=end == total)
    if matches:
        meta["filters"] = matches
    if args.format == "geojson":
        return geojson_envelope(points, meta)
    return result_envelope([dict(p["properties"], coordinates=p["geometry"]["coordinates"])
                            for p in points], meta)


def read_page(url, filters, args, total, matches):
    page = request(url, **filters, f="geojson", outFields=",".join(FIELDS), outSR=4326,
                   orderByFields="LODGED_DATE DESC,OBJECTID ASC",
                   resultOffset=args.offset, resultRecordCount=args.limit)
    if page["type"] != "FeatureCollection" or page["crs"]["properties"]["name"] != "EPSG:4326":
        raise ValueError("Unexpected feature collection or coordinates")
    features = page["features"]
    if not isinstance(features, list) or len(features) != min(args.limit, total - args.offset):
        raise ValueError("Incomplete page or changed count. Repeat the search.")
    end = args.offset + len(features)
    properties = page.get("properties", {})
    if not isinstance(properties, dict) or properties.get("exceededTransferLimit", False) is not (end < total):
        raise ValueError("Transfer flag disagrees with council count")
    points, skipped, missing = parse_points(features, args, matches)
    return points, skipped, missing, end


def query(argv):
    try:
        return search(arguments(argv))
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, PUBLISHER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(SOURCE, PUBLISHER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify council records: {exc}", provenance(SOURCE, PUBLISHER))


def main(argv):
    data = query(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["warning"])
        if m.get("filters"):
            print(" | ".join(f"{k}: {v}" for k, v in m["filters"].items()))
        print(f"{PUBLISHER} | {m['returned']} of {m['total']} records "
              f"at offset {m['offset']} | next offset {m['next_offset'] if not m['paging_complete'] else 'none'}")
        for r in data["results"]:
            print(" | ".join(f"{k}: {v if v is not None else 'unknown'}" for k, v in r.items()))
        print(f"{m['source_url']} | data edited {m['latest_data']} | retrieved {m['retrieved_at']} | {LICENCE}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
