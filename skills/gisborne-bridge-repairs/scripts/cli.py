#!/usr/bin/env python3
"""Canonical Python CLI for gisborne-bridge-repairs."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import add_spatial_arguments, geojson_envelope, error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://services2.arcgis.com/Z0aWguFDHESYteHT/arcgis/rest/services/GDC_RemediationTrackerBridges_Master_26092024_PublicView/FeatureServer/0"
PUBLISHER = "Gisborne District Council"
LICENCE = "© Gisborne District Council. Non-commercial personal or internal business use only. Credit source."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


QUERY = SOURCE_URL + "/query?where=1%3D1&f=json&"
FIELDS = "objectid,owner_road_name,site_name,phase,phase_category,estimated_completion_date,last_edited_date,event"
FILTERS = ("road", "site", "category", "phase", "event")
QUARTERS = ("Jan-Mar", "Apr-Jun", "Jul-Sep", "Oct-Dec")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={"services2.arcgis.com"}, timeout=15,
    )
    if final != url:
        raise ValueError("Unexpected redirect from ArcGIS")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and data.keys() & {"next", "nextPage", "resultPaginationToken"}:
        raise ValueError("Unexpected pagination")
    return data


def query(options):
    data = fetch_json(QUERY + options)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated response")
    if options != "returnCountOnly=true" and data.get("objectIdFieldName") != "objectid":
        raise ValueError("bridge identifier changed")
    return data


def timestamp(ms):
    if type(ms) is not int or not -2208988800000 <= ms < 4102444800000:
        raise ValueError("invalid ArcGIS timestamp")
    return datetime.fromtimestamp(ms / 1000, NZ)


def parse(feature, now):
    attrs = feature["attributes"]
    if set(attrs) != set(FIELDS.split(",")) or type(attrs["objectid"]) is not int:
        raise ValueError("missing or changed remediation fields")
    for key in ("owner_road_name", "site_name", "phase_category", "phase", "event"):
        if key == "event" and attrs[key] is None:
            continue
        if not isinstance(attrs[key], str) or not attrs[key].strip() or "\ufffd" in attrs[key]:
            raise ValueError(f"unreadable {key}")
    lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
    if not (176 < lon < 180 and -40 < lat < -36):
        raise ValueError("point outside Gisborne region")
    edited = timestamp(attrs["last_edited_date"])
    if edited.year < 2000 or edited > now:
        raise ValueError("unexpected record edit time")
    quarter, issue = None, None
    if attrs["estimated_completion_date"] is not None:
        estimate = timestamp(attrs["estimated_completion_date"])
        if estimate.year < 2000:
            issue = f"implausible source year {estimate.year}"
        else:
            quarter = f"{QUARTERS[(estimate.month - 1) // 3]} {estimate.year}"
    return dict(id=attrs["objectid"], road=attrs["owner_road_name"], site=attrs["site_name"],
                category=attrs["phase_category"], phase=attrs["phase"], event=attrs["event"],
                estimated_completion_quarter=quarter, estimate_issue=issue, edited=edited.isoformat(),
                longitude=lon, latitude=lat)


def verify_empty(page):
    # ArcGIS omits geometryType and spatialReference on an empty feature set.
    if page != {"objectIdFieldName": "objectid", "globalIdFieldName": "globalid",
                "uniqueIdField": {"name": "objectid", "isSystemMaintained": True}, "features": []}:
        raise ValueError("Unverified empty map reply")


def load():
    index = query("returnIdsOnly=true")
    ids = index["objectIds"]
    if ids is None:
        totals = query("returnCountOnly=true")
        if totals != {"count": 0} or type(totals["count"]) is not int:
            raise ValueError("Unverified project count")
        ids = []
    if (not isinstance(ids, list) or not all(type(i) is int for i in ids)
            or len(ids) != len(set(ids))):
        raise ValueError("invalid project index")
    if "count" in index and (type(index["count"]) is not int or index["count"] != len(ids)):
        raise ValueError("Inconsistent project count")
    data = query(f"outFields={FIELDS}&outSR=4326&orderByFields=objectid")
    if not ids:
        if data.keys() - {"objectIdFieldName", "uniqueIdField", "globalIdFieldName", "features",
                          "geometryType", "spatialReference", "fields", "count", "exceededTransferLimit"}:
            raise ValueError("Unexpected empty project page")
        if index.keys() - {"objectIdFieldName", "objectIds", "count"}:
            raise ValueError("Unexpected empty project index")
        if "geometryType" not in data and "spatialReference" not in data:
            verify_empty(data)
            return [], datetime.now(NZ), []
    if (data.get("geometryType") != "esriGeometryPoint" or data["spatialReference"]["wkid"] != 4326
            or not isinstance(data["features"], list)):
        raise ValueError("expected WGS84 project points")
    now = datetime.now(NZ)
    features = data["features"]
    count = data.get("count", len(features))
    if type(count) is not int or count != len(features) or len(features) != len(ids):
        raise ValueError("incomplete or changing set of projects")
    rows, seen = [], set()
    expected = set(ids)
    for feature in features:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        oid = attrs.get("objectid") if isinstance(attrs, dict) else None
        if type(oid) is not int:
            continue
        if oid in seen or oid not in expected:
            raise ValueError("duplicate or changed project identifier")
        seen.add(oid)
        try:
            rows.append(parse(feature, now))
        except (ValueError, KeyError, TypeError, OverflowError, OSError):
            continue
    skipped = sorted(expected.difference(r["id"] for r in rows))
    return rows, now, skipped


def normal(value):
    text = re.sub(r"[().]", " ", plain(value))
    return " ".join(re.sub(r"\brd\b", "road", text).split())


def select(rows, args):
    for key in FILTERS:
        term = getattr(args, key)
        if term is not None:
            needle = normal(term)
            # Keep the original road/site substring search, including literal punctuation.
            literal = plain(term) if key in ("road", "site") else ""
            if not needle and not literal:
                raise InputError(f"empty {key}")
            rows = [r for r in rows if (needle and needle in normal(r[key]))
                    or (literal and literal in plain(r[key]))]
    if args.bbox:
        west, south, east, north = args.bbox
        rows = [r for r in rows if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    return rows


def point(row):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]},
            "properties": {k: v for k, v in row.items() if k not in ("longitude", "latitude")}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gisborne bridge repair map", allow_abbrev=False)
    for key in FILTERS:
        parser.add_argument("--" + key, help=f"match part of the project {key}")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format=geojson" in argv or any(
        value == "--format" and argv[i + 1] == "geojson" for i, value in enumerate(argv[:-1]))
    try:
        args = parser.parse_args(argv)
        projects, now, skipped = load()
        rows = select(projects, args)
        if skipped and not rows:
            raise ValueError(f"Cannot verify matches. Skipped {len(skipped)} unreadable project ID(s) {skipped}")
        latest = max((datetime.fromisoformat(r["edited"]) for r in projects), default=None)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest.isoformat() if latest else None)
        note = ("Map records may be stale. Category and phase are separate. "
                "Estimates do not establish completion or road access.")
        if skipped:
            note += (f" Skipped {len(skipped)} unreadable project ID(s) {skipped} before filtering."
                     " Latest edit covers readable records only.")
        if not rows:
            note += " None listed for this selection. Road access unknown."
        if latest and (now - latest).days >= 30:
            note += " Even the most recent record edit is at least 30 days old."
        meta.update(total=len(projects) + len(skipped), returned=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped_ids=skipped,
                    time_zone="Pacific/Auckland", coordinates="WGS84 degrees", note=note)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if machine:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.format == "geojson":
        print(json.dumps(geojson_envelope([point(r) for r in rows], meta), ensure_ascii=False))
    elif args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{len(rows)} of {meta['total']} projects | latest edit {meta.get('latest_data', 'unknown')} (Pacific/Auckland)")
        print(note)
        for r in rows:
            estimate = r["estimated_completion_quarter"] or "unknown"
            if r["estimate_issue"]:
                estimate += f" ({r['estimate_issue']})"
            print(f"#{r['id']} {r['site']} | {r['road']} | category {r['category']} | phase {r['phase']} | "
                  f"event {r['event'] or 'unknown'} | estimate {estimate} | edited {r['edited']} | "
                  f"WGS84 {r['longitude']}, {r['latitude']}")
        print(LICENCE)
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
