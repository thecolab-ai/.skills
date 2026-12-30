#!/usr/bin/env python3
"""Read the point listings on Hunter Water's current water outages map."""
import html
import re
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
import time
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services7.arcgis.com"
LAYER = "https://services7.arcgis.com/9nlQUywsHzFwAwIM/arcgis/rest/services/Outage_Map_Primary_View/FeatureServer/0"
MAP = "https://www.hunterwater.com.au/water-and-environment/your-water-supply/current-water-outages"
ITEM = "73c65b5d60e24bf392914fe206264dde"
OWNER = "Hunter Water Corporation"
LICENCE = "© Hunter Water Corporation. Permission restrictions apply."
NOTICE = ("Only classified map point listings. A report is not confirmation of a water outage. "
          "Works can change. Property supply and restoration unknown. Missing values are unknown.")
STATES = {"reported": "RAISED", "planned": "PLANNED", "current": "WATER_OFF", "completed": "WATER_ON"}
TIMES = ("planned_water_off", "planned_water_on", "actual_water_off", "actual_water_on")
STRINGS = ("request_id", "outage_status", "suburbs_impacted", "streets_impacted", "proposed_streets_affected")
DURATION = "estimated_shutdown_duration"
TYPES = {"OBJECTID": "OID", **dict.fromkeys(STRINGS, "String"), **dict.fromkeys(TIMES, "Date"),
         DURATION: "Double", "no_impacted_parcels": "SmallInteger"}
QUERY = {"f": "json", "where": "outage_status IS NOT NULL", "returnGeometry": "false"}
IDS = LAYER + "/query?" + urlencode(dict(QUERY, returnIdsOnly="true"))
URL = LAYER + "/query?" + urlencode(dict(QUERY, outFields=",".join(TYPES)))


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


STREET_SUFFIXES = {"road": "rd", "street": "st", "place": "pl", "avenue": "ave", "av": "ave",
                   "drive": "dr", "close": "cl", "lane": "ln", "parade": "pde", "court": "ct"}


def street_matches(term, name):
    name = plain(name).rstrip(".")
    prefix, _, suffix = term.rpartition(" ")
    if suffix not in STREET_SUFFIXES and suffix not in STREET_SUFFIXES.values():
        return term in name
    # Match the ending as a word. "Street" must not find the "st" in Christo Rd.
    base, _, ending = name.rpartition(" ")
    return (base.endswith(prefix)
            and STREET_SUFFIXES.get(ending, ending) == STREET_SUFFIXES.get(suffix, suffix))


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000,
        accept="application/json,*/*", expect_json=True)

    def target(address):
        parts = urlsplit(address)
        return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"),
                sorted(parse_qsl(parts.query, keep_blank_values=True)))

    if target(final) != target(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    return json.loads(body.decode("utf-8"))


def fetch(url):
    data = fetch_json(url)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("Invalid or truncated ArcGIS response")
    return data


def stamp(value):
    if type(value) is not int or value < 1_000_000_000_000:
        raise ValueError("Invalid millisecond timestamp")
    return datetime.fromtimestamp(value / 1000, timezone.utc)


def snapshot(layer, now):
    if layer["serviceItemId"] != ITEM or layer["dateFieldsTimeReference"]["timeZone"] != "UTC":
        raise ValueError("Changed layer or time reference")
    updated = stamp(layer["editingInfo"]["dataLastEditDate"])
    if updated > now + timedelta(minutes=2):
        raise ValueError("Future layer edit time. Supply status unknown")
    return updated


def convert(row, now, zone):
    parcels = row["no_impacted_parcels"]
    if parcels is not None and (type(parcels) is not int or parcels < 0):
        raise ValueError("Invalid parcel count")
    result = dict(objectid=row["OBJECTID"], no_impacted_parcels=parcels)
    for field in STRINGS:
        v = row[field]
        if v is not None and (not isinstance(v, str) or "\ufffd" in v):
            raise ValueError(f"Unusable {field}")
        result[field] = v if v and v.strip() else None
    if not result["request_id"] or result["outage_status"] not in STATES.values():
        raise ValueError("Missing request ID or unknown category")
    kind = next(k for k, v in STATES.items() if v == row["outage_status"])
    result["category"] = kind
    duration = row[DURATION]
    if duration is not None and (type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0):
        raise ValueError("Invalid duration")
    result["estimated_shutdown_hours"] = duration or None
    dates = {key: None if row[key] is None or row[key] == 0 else stamp(row[key]) for key in TIMES}
    for start, end in (TIMES[:2], TIMES[2:]):
        if dates[start] and dates[end] and dates[start] > dates[end]:
            raise ValueError("Inverted outage times")
    if any(dates[k] and dates[k] > now + timedelta(minutes=2) for k in TIMES[2:]):
        raise ValueError("Future actual time")
    for key, dt in dates.items():
        result[key] = dt.astimezone(zone).isoformat() if dt else None
    result["time_note"] = None
    if kind == "planned" and dates["planned_water_off"] and dates["planned_water_off"] < now:
        result["time_note"] = "Listed as planned despite elapsed start. Actual interruption unknown."
    return result


def parse(data, ids, now):
    zone = ZoneInfo("Australia/Sydney")
    if data["objectIdFieldName"] != "OBJECTID" or ids["objectIdFieldName"] != "OBJECTID":
        raise ValueError("Changed object identifier")
    expected = ids["objectIds"]
    if "count" in ids and (type(ids["count"]) is not int or ids["count"] != len(expected)):
        raise ValueError("Inconsistent map count")
    if (not isinstance(expected, list) or any(type(i) is not int for i in expected)
            or len(expected) != len(set(expected))):
        raise ValueError("No verifiable set of mapped listings")
    features = data["features"]
    if not isinstance(features, list) or len(features) != len(expected):
        raise ValueError("Partial or changing map")
    # Accept both the full field schema and the live service's compact empty reply.
    if not features:
        allowed = {"objectIdFieldName", "uniqueIdField", "globalIdFieldName", "features", "exceededTransferLimit"}
        if "fields" in data:
            allowed.update(("fields", "geometryType", "spatialReference"))
        if (set(ids) - {"objectIdFieldName", "objectIds", "exceededTransferLimit"}
                or set(data) - allowed or data.get("geometryType", "esriGeometryPoint") != "esriGeometryPoint"):
            raise ValueError("Unrecognised empty outage response")
        if "fields" not in data or "uniqueIdField" in data or "globalIdFieldName" in data:
            if (data.get("uniqueIdField") != {"name": "OBJECTID", "isSystemMaintained": True}
                    or data["uniqueIdField"]["isSystemMaintained"] is not True
                    or data.get("globalIdFieldName") != ""):
                raise ValueError("Invalid empty outage metadata")
        if "fields" not in data:
            return [], []
    fields = {f["name"]: f["type"] for f in data["fields"]}
    if any(fields[k] != "esriFieldType" + t for k, t in TYPES.items()):
        raise ValueError("Changed outage fields")
    remaining = set(expected)
    rows, skipped = [], []
    for feature in features:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        if isinstance(attrs, dict) and "outage_status" in attrs and attrs["outage_status"] is None:
            raise ValueError("Classified outage filter was not honoured")
        oid = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
        if type(oid) is not int:
            continue  # Unidentified rows are accounted for by the ID manifest below.
        if oid not in remaining:
            raise ValueError("Unexpected or repeated map point")
        remaining.remove(oid)
        try:
            rows.append(convert(attrs, now, zone))
        except (KeyError, ValueError, TypeError, OSError, OverflowError):
            skipped.append(oid)
    return rows, skipped + sorted(remaining)


def lookup(args, meta):
    term = plain(args.suburb) if args.suburb is not None else None
    request = args.request.strip() if args.request is not None else None
    street = plain(args.street).rstrip(". ") if args.street is not None else None
    if term == "" or request == "" or street == "":
        raise InputError("Supply a nonblank suburb, street or request ID")
    layer = fetch(LAYER + "?f=json")
    updated = snapshot(layer, datetime.now(timezone.utc))
    meta["latest_data"] = updated.isoformat().replace("+00:00", "Z")
    time.sleep(1)
    ids = fetch(IDS)
    time.sleep(1)
    data = fetch(URL)
    now = datetime.now(timezone.utc)
    snapshot(layer, now)
    if now - updated > timedelta(minutes=15):
        meta["notice"] += " Layer edit over 15 minutes old. Supply status unknown."
    rows, skipped = parse(data, ids, now)
    if skipped:
        warning = f"Skipped {len(skipped)}. Unreadable map IDs " + ", ".join(map(str, skipped))
        meta.update(partial=True, skipped_ids=skipped, warning=warning)
        meta["notice"] += " " + warning
    missing = sum(not r["suburbs_impacted"] for r in rows)
    matches = [r for r in rows if (not term or term in plain(r["suburbs_impacted"] or ""))
               and (not street or any(street_matches(street, name)
                                      for key in ("streets_impacted", "proposed_streets_affected")
                                      for name in (r[key] or "").split(",")))
               and (not request or request == r["request_id"]) and (not args.category or args.category == r["category"])]
    meta.update(total_points=len(ids["objectIds"]), returned=len(matches), paging_complete=not skipped,
                points_without_suburb=missing,
                retrieved_at=now.isoformat().replace("+00:00", "Z"), timezone="Australia/Sydney")
    if skipped and not matches:
        raise ValueError("Cannot verify a match. " + warning)
    if not rows:
        meta["notice"] = "No mapped outages listed. Property supply unknown. " + meta["notice"]
    elif not matches:
        raise InputError(f"No matching point. {missing} points lack suburbs. Property supply unknown.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", choices=STATES)
    parser.add_argument("--suburb", help="part of the suburbs_impacted field")
    parser.add_argument("--street", help="part of a listed impacted or proposed street")
    parser.add_argument("--request", help="exact map request ID")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(notice=NOTICE, map_url=MAP, layer_url=LAYER + "?f=json")
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        payload = error_envelope(6, f"Cannot verify Hunter Water map: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{MAP}\n{URL}\nLayer edit {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_points']} points · {meta['points_without_suburb']} without suburbs.")
        print(meta["notice"])
        for row in payload["results"]:
            print(f"\n{row['request_id']} · point {row['objectid']} · {row['category']} ({row['outage_status']}) · "
                  f"{row['suburbs_impacted'] or 'unknown suburb'}")
            parcels = row["no_impacted_parcels"]
            print("Impacted parcels", parcels if parcels is not None else "unknown")
            for key in (*STRINGS[3:], *TIMES, "estimated_shutdown_hours"):
                print(key.replace("_", " "), row[key] or "unknown")
            if row["time_note"]:
                print(row["time_note"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
