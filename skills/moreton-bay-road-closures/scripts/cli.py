#!/usr/bin/env python3
"""Read City of Moreton Bay weather closure reports at individual map points."""
import html
import re
import unicodedata
import argparse
import json
import sys
from urllib.parse import parse_qsl, urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "services-ap1.arcgis.com"
LAYER = f"https://{HOST}/152ojN3Ts9H3cdtl/arcgis/rest/services/RoadClosureProdView/FeatureServer/0"
OWNER = "City of Moreton Bay"
FIELDS = ["OBJECTID", "ID", "STATUS", "REASON", "ROAD", "DESCRIPTION", "SUBURB", "UPDATETIME", "LOCATION"]
QUERY = LAYER + "/query?where=1%3D1&outFields=" + ",".join(FIELDS) + "&outSR=4326&f=json"
COUNT = LAYER + "/query?where=1%3D1&returnCountOnly=true&f=json"
AEST = timezone(timedelta(hours=10))
LABELS = ("Open", "Closed", "Unconfirmed")
NOTICE = ("Last reported point labels only. Open and missing reports cannot establish current access or safety. "
          "Reasons can refer to past events. State road coverage incomplete. Times AEST (UTC+10).")


def fetch_json(url, **options):
    options.update(accept="application/json,*/*", expect_json=True)
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if (not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False
            or any(k in data for k in ("next", "nextPage", "nextRecord"))):
        raise ValueError("unavailable or incomplete layer")
    return data


def points(data, count, now):
    if count == 0 and "fields" not in data:
        # The service omits field and geometry metadata when the query matches nothing.
        if (data != {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
                     "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
                or data["uniqueIdField"]["isSystemMaintained"] is not True):
            raise ValueError("unverified empty road closure layer")
        return [], []
    schema = {f["name"]: f["type"] for f in data["fields"]}
    expected = dict.fromkeys(FIELDS, "esriFieldTypeString")
    expected.update(OBJECTID="esriFieldTypeOID", UPDATETIME="esriFieldTypeDate")
    if (schema != expected or len(data["fields"]) != len(schema)
            or data["objectIdFieldName"] != "OBJECTID"
            or data["geometryType"] != "esriGeometryPoint" or data["spatialReference"]["wkid"] != 4326
            or not isinstance(data["features"], list) or len(data["features"]) != count):
        raise ValueError("changed columns, coordinates or point count")
    rows, skipped, seen = [], [], set()
    for index, feature in enumerate(data["features"], 1):
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        oid = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
        if type(oid) is int:
            if oid in seen:
                raise ValueError("duplicate OBJECTID in layer")
            seen.add(oid)
        try:
            rows.append(point(feature, now))
        except (ValueError, KeyError, TypeError, OverflowError):
            name = f"point {index}"
            if isinstance(attrs, dict):
                name += f" ({attrs.get('ROAD') or 'unknown road'}, OBJECTID {attrs.get('OBJECTID')})"
            skipped.append(name)
    ordered = sorted(rows, key=lambda r: (r["updated_at"] or "", -r["object_id"]), reverse=True)
    return ordered, skipped


def point(feature, now):
    a, geometry = feature["attributes"], feature["geometry"]
    oid = a["OBJECTID"]
    x, y = geometry["x"], geometry["y"]
    if (type(oid) is not int or type(x) not in (int, float) or type(y) not in (int, float)
            or not (152 < x < 154 and -28 < y < -26)):
        raise ValueError("invalid point")
    if (a["STATUS"] not in LABELS or any(not isinstance(a[k], str) or not a[k].strip()
                                       for k in ("ROAD", "SUBURB", "ID", "REASON"))
            or any(a[k] is not None and not isinstance(a[k], str) for k in ("DESCRIPTION", "LOCATION"))):
        raise ValueError("missing or changed point label")
    stamp = a["UPDATETIME"]
    updated, age = None, None
    if stamp is not None:
        if type(stamp) is not int or stamp <= 0:
            raise ValueError("invalid point date")
        when = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=stamp)
        if when > now:
            raise ValueError("future point update")
        updated = when.astimezone(AEST).isoformat()
        age = int((now - when).total_seconds() // 60)
    return dict(object_id=oid, reference=a["ID"].strip(), road=a["ROAD"].strip(),
                location=(a["LOCATION"] or "").strip() or None,
                suburb=a["SUBURB"].strip(), description=(a["DESCRIPTION"] or "").strip() or None,
                reported_status=a["STATUS"], reason=a["REASON"].strip(), updated_at=updated,
                age_minutes=age, stale=None if age is None else age >= 60, longitude=x, latitude=y)


def road_name(value):
    # Only expand whole abbreviations, keeping ordinary substring searches.
    expanded = {"rd": "road", "hwy": "highway", "ave": "avenue", "st": "street", "dr": "drive"}
    return re.sub(r"(?<= )(rd|hwy|ave|st|dr)\b\.?", lambda m: expanded[m[1]], plain(value))


def lookup(args):
    if any(v is not None and not plain(v) for v in (args.road, args.suburb)):
        raise Invalid("use nonblank filters")
    reply = fetch(COUNT)
    count = reply["count"]
    if count == 0 and set(reply) != {"count"}:
        raise ValueError("unexpected empty layer count response")
    if type(count) is not int or not 0 <= count <= 2000:
        raise ValueError("invalid or oversized layer")
    rows, skipped = points(fetch(QUERY), count, datetime.now(timezone.utc))
    literal, road = plain(args.road), road_name(args.road)
    selected = []
    for r in rows:
        if literal and literal not in plain(r["road"]) and road not in road_name(r["road"]):
            continue
        if args.suburb and plain(args.suburb) != plain(r["suburb"]):
            continue
        if args.status and args.status != r["reported_status"]:
            continue
        if args.bbox:
            w, s, e, n = args.bbox
            if not (w <= r["longitude"] <= e and s <= r["latitude"] <= n):
                continue
        selected.append(r)
    warning = NOTICE
    if skipped:
        warning += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        if not selected:
            raise ValueError("No verifiable match. " + warning)
    if count and not selected:
        raise Invalid("no matching report, road conditions unknown")
    meta = provenance(QUERY, OWNER, licence="CC BY 4.0", latest_data=selected[0]["updated_at"] if selected else None)
    meta.update(total=count, returned=len(selected), paging_complete=True, partial=True, warning=warning,
                skipped_count=len(skipped), skipped=skipped,
                stale_minutes=60, undated=sum(r["updated_at"] is None for r in selected),
                stale_count=sum(r["stale"] is True for r in selected))
    if not count:
        meta["warning"] = "No reports listed. Road conditions unknown. " + NOTICE
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def display(result):
    m = result["meta"]
    print(OWNER, "|", m["returned"], "of", m["total"], "points | retrieved", m["retrieved_at"], LAYER)
    print(m["warning"])
    for r in result["results"]:
        age = "age unknown" if r["age_minutes"] is None else f"{r['age_minutes']} min old"
        location = r["description"] or r["location"] or "location detail unknown"
        print(r["road"], r["suburb"], location, r["reported_status"],
              r["reason"], r["updated_at"] or "undated", "STALE " + age if r["stale"] else age,
              f'WGS84 {r["longitude"]}, {r["latitude"]}', sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road")
    parser.add_argument("--suburb")
    parser.add_argument("--status", type=str.title, choices=LABELS)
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
        data = error_envelope(code, prefix + str(exc), provenance(LAYER, OWNER, licence="CC BY 4.0"),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
