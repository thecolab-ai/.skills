#!/usr/bin/env python3
"""Read WaterNSW public algal map labels and sample details."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "nula.waternsw.com.au"
URL = "https://nula.waternsw.com.au/arcgis/rest/services/External_Maps/AlgalAlerts/FeatureServer/0"
QUERY = URL + "/query?where=1%3D1&"
CREDIT = "© State of New South Wales through WaterNSW"
LABELS = {"0": "Green", "1": "Amber", "2": "Red"}
FIELDS = {
    "current_tox_count": "potentially_toxic_cells_per_ml",
    "current_tox_bio": "potentially_toxic_biovolume_mm3_per_l",
    "current_cyan_count": "cyanobacteria_cells_per_ml",
    "current_cyan_bio": "cyanobacteria_biovolume_mm3_per_l",
}
COLUMNS = "OBJECTID,site_code,site_name,region,current_status,first_date,dom_tox,useage,lat,long," + ",".join(FIELDS)
DATA = QUERY + "outFields=" + COLUMNS + "&returnGeometry=false&f=json"
NOTICE = ("Map labels and dated samples only. Blooms may be unreported and some waters are excluded. "
          "Current water conditions unknown. No safety determination. Samples over 14 days old flagged.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches(query, name):
    value = plain(name)
    if query in value:
        return True
    return "at" in query.split() and query in plain(name.replace("@", " at "))


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def check_url(requested, final):
    # Compare decoded pairs, retaining duplicate and blank parameters.
    expected, actual = urlsplit(requested), urlsplit(final)
    query = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != query):
        raise ValueError("Source changed the requested path or search parameters")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1000000,
                                         accept="application/json,*/*", expect_json=True)
    check_url(url, final)
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit") or data.get("next"):
        raise ValueError("Unexpected or truncated ArcGIS response")
    return data


def reports():
    layer = fetch(URL + "?f=json")
    legend = layer["drawingInfo"]["renderer"]
    colors = {item["value"]: item["label"] for item in legend["uniqueValueInfos"]}
    if (legend["field1"] != "current_status" or colors != LABELS
            or len(legend["uniqueValueInfos"]) != len(colors)
            or layer["dateFieldsTimeReference"]["timeZone"] != "UTC"):
        raise ValueError("Changed alert legend or time zone")
    index = fetch(QUERY + "returnIdsOnly=true&f=json")
    ids = index["objectIds"]
    if ids is None:
        # This service returns null for an empty ID query. Confirm it independently.
        if index != {"objectIdFieldName": "OBJECTID", "objectIds": None} or fetch(DATA) != {
            "objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
            "geometryType": "esriGeometryPoint", "spatialReference": {"wkid": 7844, "latestWkid": 7844},
            "features": [],
        }:
            raise ValueError("Unverified empty site list")
        return []
    if (index.get("objectIdFieldName", "OBJECTID") != "OBJECTID"
            or not isinstance(ids, list) or not ids or any(type(i) is not int for i in ids)
            or len(ids) != len(set(ids))
            or len(ids) > layer["maxRecordCount"]):
        raise ValueError("Cannot verify full set of site IDs in one response")
    report = fetch(DATA)
    features = report["features"]
    if report.get("objectIdFieldName", "OBJECTID") != "OBJECTID" or not isinstance(features, list):
        raise ValueError("Invalid feature list")
    items = [f["attributes"] for f in features]
    if (len(items) != len(ids) or any(type(r["OBJECTID"]) is not int for r in items)
            or set(ids) != {r["OBJECTID"] for r in items}):
        raise ValueError("Site list changed or incomplete")
    return items


def site(item, now, warnings=None):
    if warnings is None:
        warnings = []
    code = item["site_code"].strip()
    name = item["site_name"].strip()
    if not plain(name) or not plain(code) or type(item["first_date"]) is not int:
        raise ValueError("Missing site details or sample date")
    stamp = datetime.fromtimestamp(item["first_date"] / 1000, timezone.utc)
    if stamp > now or stamp.year < 2000:
        raise ValueError("Unexpected sample date")
    row = dict(code=code, site=name, region=item["region"], map_label=LABELS[item["current_status"]],
               sampled_at=stamp.astimezone(ZoneInfo("Australia/Sydney")).isoformat(),
               older_than_14_days=now - stamp > timedelta(days=14))
    for source, field in (("dom_tox", "dominant_toxic_species"), ("useage", "usage")):
        value = item.get(source)
        if value is not None and not isinstance(value, str):
            warnings.append(f"{code} — invalid {field}, reported as unknown")
            value = None
        row[field] = (value or "").strip() or None
    for source, field, limit in (("lat", "latitude", 90), ("long", "longitude", 180)):
        value = item.get(source)
        if value is not None and (type(value) not in (int, float) or not -limit <= value <= limit):
            warnings.append(f"{code} — invalid {field}, reported as unknown")
            value = None
        row[field] = value
    for source, field in FIELDS.items():
        value = item[source]
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
            raise ValueError(f"Unexpected {field}")
        row[field] = value
    return row


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", required=True, help="part of site name or exact map site code")
    parser.add_argument("--json", action="store_true")
    meta = provenance(DATA, "WaterNSW", licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        query = plain(args.site)
        if not query:
            raise InvalidInput("Provide part of a name or an exact site code")
        items = reports()
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        rows, skipped, field_warnings = [], [], []
        codes = Counter(plain(r.get("site_code")) for r in items)
        for item in items:
            try:
                warnings = []
                row = site(item, now, warnings)
                code = plain(row["code"])
                if codes[code] > 1:
                    raise ValueError("Duplicate site code")
            except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
                label = item.get("site_code") or item.get("site_name") or "unnamed"
                skipped.append(f"{label} (OBJECTID {item['OBJECTID']}) — {exc}")
                continue
            if code == query or matches(query, row["site"]):
                rows.append(row)
                field_warnings.extend(warnings)
        meta.update(skipped_count=len(skipped), skipped=skipped)
        if field_warnings:
            meta["field_warnings"] = field_warnings
        if skipped and not rows:
            raise ValueError("Cannot verify a match with skipped sites")
        if items and not rows:
            raise InvalidInput("No matching map site. Conditions unknown.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Unverified WaterNSW map: {exc}", meta)
    latest = max((r["sampled_at"] for r in rows), key=datetime.fromisoformat, default=None)
    meta.update(latest_data=latest, timezone="Australia/Sydney", map_sites=len(items),
                returned=len(rows), paging_complete=True, notice=NOTICE)
    if not items:
        meta["notice"] = "No sites listed. Algae conditions unknown. " + NOTICE
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    else:
        for warning in meta.get("field_warnings", []):
            print(warning, file=sys.stderr)
        if meta.get("skipped_count"):
            print(f"Skipped {meta['skipped_count']} sites — " + " | ".join(meta["skipped"]), file=sys.stderr)
        if "error" in result:
            print(result["error"]["message"], file=sys.stderr)
            return result["error"]["code"]
        print(f"{CREDIT} • {DATA} • retrieved {meta['retrieved_at']}\n{meta['notice']}")
        print(f"{meta['returned']} of {meta['map_sites']} map sites • Australia/Sydney")
        for r in result["results"]:
            print(r["code"], r["site"], r["region"] or "region unknown", "• map", r["map_label"])
            print("  Sample", r["sampled_at"], "• over 14 days old" if r["older_than_14_days"] else "")
            print("  Dominant toxic species", r["dominant_toxic_species"] or "unknown")
            print("  Listed usage", r["usage"] or "unknown")
            print("  Latitude / longitude", *(r[k] if r[k] is not None else "unknown" for k in ("latitude", "longitude")))
            for field in FIELDS.values():
                print(" ", field.replace("_", " "), r[field] if r[field] is not None else "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
