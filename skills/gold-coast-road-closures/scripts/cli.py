#!/usr/bin/env python3
"""Read temporary closure sections in the City of Gold Coast road layer."""
import html
import re
import unicodedata
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "services.arcgis.com"
LAYER = f"https://{HOST}/3vStCH7NDoBOZ5zn/arcgis/rest/services/Temporary_Road_Closure/FeatureServer/0"
OWNER = "City of Gold Coast"
FIELDS = ["OBJECTID", "TRC_ID", "ACTIVE_CLOSURE", "STREET", "SUBURB", "START_DATE", "FINISH_DATE",
          "OPERATION_TIMES", "CLOSURE_CATEGORY", "CLOSURE_EXTENT", "COMMENTS"]
QUERY = LAYER + "/query?where=1%3D1&"
PAGE = 1000
AEST = timezone(timedelta(hours=10))
NOTICE = ("Temporary closure records, not live conditions. The source marks even future and past dates active. "
          "Dates and operating times shown separately in Queensland AEST. Finish inclusivity unknown. "
          "Missing locations can prevent matches. Source comments may be abbreviated.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def crosses(a, b, box):
    # Clip the segment's parameter interval to both axis ranges, including edges.
    lo, hi = 0.0, 1.0
    for i in (0, 1):
        diff = b[i] - a[i]
        if diff == 0:
            if not box[i] <= a[i] <= box[i+2]:
                return False
        else:
            start, end = sorted(((box[i] - a[i]) / diff, (box[i+2] - a[i]) / diff))
            lo, hi = max(lo, start), min(hi, end)
    return lo <= hi


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000,
                                         accept="application/json,*/*", expect_json=True)
    requested, landed = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True, strict_parsing=True)
    actual = parse_qs(landed.query, keep_blank_values=True, strict_parsing=True)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or expected != actual):
        raise ValueError("Redirect changed the requested page or filters")
    return json.loads(body.decode("utf-8"))


def get(url):
    data = fetch_page(url)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or any(k in data for k in ("error", "next", "nextPage")):
        raise ValueError("unavailable or changed layer")
    return data


def stamp(value):
    if type(value) is not int or value < 1_000_000_000_000:
        raise ValueError("unexpected date")
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=value)).astimezone(AEST)


def text(value):
    if value is None:
        return None
    if not isinstance(value, str) or "\ufffd" in value:
        raise ValueError("unexpected label")
    return value.strip() or None


def section(feature, today):
    a = feature["attributes"]
    dates = [a["START_DATE"], a["FINISH_DATE"]]
    if any(v is not None and type(v) is not int for v in dates):
        raise ValueError("invalid date type")
    suspect = [v is not None and not 1_000_000_000_000 <= v < 4_102_444_800_000 for v in dates]
    start, finish = [stamp(v).date() if v is not None and not bad else None for v, bad in zip(dates, suspect)]
    if start and finish and start > finish:
        raise ValueError("reversed dates")
    if a["ACTIVE_CLOSURE"] not in ("Yes", "No") or not text(a["CLOSURE_EXTENT"]):
        raise ValueError("missing activity or extent")
    paths = None
    if feature.get("geometry") is not None:
        paths = feature["geometry"]["paths"]
        if not isinstance(paths, list) or not paths:
            raise ValueError("missing paths")
        for path in paths:
            if not isinstance(path, list) or len(path) < 2:
                raise ValueError("short path")
            for x, y in path:
                if type(x) not in (int, float) or type(y) not in (int, float) or not (152 < x < 154 and -29 < y < -27):
                    raise ValueError("invalid point")
    props = dict(object_id=a["OBJECTID"], reference=text(a["TRC_ID"]), street=text(a["STREET"]),
                 suburb=text(a["SUBURB"]), source_active=a["ACTIVE_CLOSURE"], extent=text(a["CLOSURE_EXTENT"]),
                 category=text(a["CLOSURE_CATEGORY"]), comments=text(a["COMMENTS"]), mapped=paths is not None,
                 suspect_start=suspect[0], suspect_finish=suspect[1],
                 start_date=start.isoformat() if start else None, finish_date=finish.isoformat() if finish else None,
                 past_finish=finish < today if finish else None, future_start=start > today if start else None,
                 operation_times=text(a["OPERATION_TIMES"]))
    return dict(type="Feature", properties=props,
                geometry=dict(type="MultiLineString", coordinates=paths) if paths else None)


def edited():
    data = get(LAYER + "?f=json")
    if data["dateFieldsTimeReference"]["timeZone"] != "UTC":
        raise ValueError("unexpected date reference")
    return stamp(data["editingInfo"]["dataLastEditDate"])


def load():
    version = edited()
    index = get(QUERY + "returnIdsOnly=true&f=json")
    ids = index["objectIds"]
    if not ids and index not in ({"objectIdFieldName": "OBJECTID", "objectIds": []}, {"objectIds": []}):
        raise ValueError("Unverified empty section index")
    if "count" in index and (type(index["count"]) is not int or index["count"] != len(ids)):
        raise ValueError("Inconsistent map count")
    if (index.get("objectIdFieldName", "OBJECTID") != "OBJECTID"
            or not isinstance(ids, list) or len(ids) > 10000 or any(type(i) is not int for i in ids)
            or len(set(ids)) != len(ids) or index.get("exceededTransferLimit", False) is not False):
        raise ValueError("duplicate or incomplete section IDs")
    expected = dict.fromkeys(FIELDS, "esriFieldTypeString")
    expected.update(OBJECTID="esriFieldTypeOID", START_DATE="esriFieldTypeDate", FINISH_DATE="esriFieldTypeDate")
    ids = sorted(ids)
    rows, skipped = [], []
    today = datetime.now(AEST).date()
    for offset in range(0, max(1, len(ids)), PAGE):
        url = (QUERY + "outFields=" + ",".join(FIELDS) + "&outSR=4326&f=json&orderByFields=OBJECTID"
               + f"&resultRecordCount={PAGE}&resultOffset={offset}")
        data = get(url)
        # The compact zero-result reply omits the schema. Full replies still
        # need the standard field, geometry, ID and transfer-limit checks below.
        if not ids and "fields" not in data:
            compact = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
                       "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
            if (index.get("objectIdFieldName") != "OBJECTID" or data != compact
                    or data["uniqueIdField"]["isSystemMaintained"] is not True):
                raise ValueError("Unverified empty closure query")
            break
        features = data["features"]
        if (data.get("objectIdFieldName", "OBJECTID") != "OBJECTID"
                or data["geometryType"] != "esriGeometryPolyline" or data["spatialReference"]["wkid"] != 4326
                or len(data["fields"]) != len(expected)
                or {f["name"]: f["type"] for f in data["fields"]} != expected
                or not isinstance(features, list)
                or any(type(x["attributes"]["OBJECTID"]) is not int for x in features)
                or [x["attributes"]["OBJECTID"] for x in features] != ids[offset:offset+PAGE]
                or data.get("exceededTransferLimit", False) is not (offset + PAGE < len(ids))):
            raise ValueError("changed columns, coordinates or incomplete page")
        for feature in features:
            try:
                rows.append(section(feature, today))
            except (KeyError, ValueError, TypeError) as exc:
                attrs = feature["attributes"]
                ref = attrs.get("TRC_ID")
                skipped.append(dict(object_id=attrs["OBJECTID"], reference=ref if isinstance(ref, str) else None,
                                    reason=str(exc)))
    if rows and (not any(f["properties"]["start_date"] for f in rows)
                 or not any(f["properties"]["street"] for f in rows)):
        raise ValueError("no usable street or start date")
    if edited() != version or version > datetime.now(AEST):
        raise ValueError("source changed during query or future edit")
    return version, rows, skipped


def lookup(args):
    exact = {"suburb": args.suburb, "reference": args.reference, "extent": args.extent, "category": args.category}
    if any(v is not None and not plain(v) for v in (args.street, *exact.values())):
        raise Invalid("use nonblank filters")
    version, rows, skipped = load()
    selected = []
    for feature in rows:
        r = feature["properties"]
        if args.street and plain(args.street) not in plain(r["street"]):
            continue
        if any(value and plain(value) != plain(r[key]) for key, value in exact.items()):
            continue
        if args.bbox and (not feature["geometry"] or not any(crosses(a, b, args.bbox)
                          for path in feature["geometry"]["coordinates"] for a, b in zip(path, path[1:]))):
            continue
        selected.append(feature)
    meta = provenance(LAYER, OWNER, licence="CC BY 3.0", latest_data=version.isoformat())
    age = datetime.now(AEST) - version
    meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped),
                warning=("Layer edit over seven days old. " if age > timedelta(days=7) else "") + NOTICE,
                date_basis="layer data edit", unmapped=sum(not f["geometry"] for f in rows),
                missing_street=sum(not f["properties"]["street"] for f in rows),
                missing_suburb=sum(not f["properties"]["suburb"] for f in rows))
    meta["partial"] = bool(skipped or meta["missing_street"] or meta["missing_suburb"] or meta["unmapped"])
    if meta["total"] and not selected:
        return error_envelope(6 if skipped else 2, "No matching readable section. Road conditions unknown.", meta)
    if not rows:
        meta["warning"] += " No sections listed. Road conditions unknown."
    if args.format == "geojson":
        return geojson_envelope(selected, meta)
    return result_envelope([f["properties"] for f in selected], meta)


def display(result):
    m = result["meta"]
    print(OWNER, "|", m["returned"], "of", m["total"], "sections | edit", m["latest_data"])
    print("Readable sections missing street", m["missing_street"], "suburb", m["missing_suburb"], "unmapped", m["unmapped"])
    print(m["warning"])
    for r in result["results"]:
        print(r["object_id"], r["reference"] or "unknown", r["street"] or "unknown", r["suburb"] or "unknown",
              r["extent"], r["category"] or "unknown", sep=" | ")
        print(r["start_date"] or "unknown", "to", r["finish_date"] or "unknown", "| hours",
              r["operation_times"] or "unknown", "| source active", r["source_active"],
              "(past finish)" if r["past_finish"] else "(future start)" if r["future_start"] else "")
        if r["suspect_start"] or r["suspect_finish"]:
            print("Implausible source date withheld")
        print(r["comments"] or "No comments listed")
    print(LAYER, "CC BY 3.0 | retrieved", m["retrieved_at"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--street")
    parser.add_argument("--suburb")
    parser.add_argument("--reference")
    parser.add_argument("--extent", help="Exact closure extent, e.g. FULL CLOSURE or FOOTPATH")
    parser.add_argument("--category", help="Exact category, e.g. SPECIAL EVENT")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = "network error: " if code in (4, 5) else "Cannot confirm conditions: "
        data = error_envelope(code, prefix + str(exc), provenance(LAYER, OWNER, licence="CC BY 3.0"),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        if meta.get("skipped"):
            print("Skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr if "error" in data else sys.stdout)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
