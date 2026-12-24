#!/usr/bin/env python3
"""Find Brisbane clearway lines intersecting a WGS84 bounding box."""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

HOST = "data.brisbane.qld.gov.au"
URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/parking-clearways"
EXPORT = URL + "/exports/json?select=objectid,category,operational_time,geo_shape&limit=-1"
OWNER = "Brisbane City Council"
LICENCE = "CC BY 4.0"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def intersects(a, b, box):
    # Intersect the segment parameter interval with each axis's allowed range.
    start, end = 0., 1.
    for p, q, low, high in zip(a, b, box[:2], box[2:]):
        if p == q:
            if not low <= p <= high:
                return False
            continue
        left, right = sorted(((low-p)/(q-p), (high-p)/(q-p)))
        start, end = max(start, left), min(end, right)
    return start <= end


def valid_point(point):
    return (isinstance(point, list) and len(point) == 2
            and all(type(v) in (float, int) for v in point)
            and 152 < point[0] < 154 and -28 < point[1] < -27)


def lines(shape):
    geometry = shape["geometry"]
    coords = geometry["coordinates"]
    if shape["type"] != "Feature" or geometry["type"] not in ("LineString", "MultiLineString"):
        raise ValueError
    parts = [coords] if geometry["type"] == "LineString" else coords
    if not isinstance(parts, list) or not parts or not all(
        isinstance(line, list) and len(line) >= 2 and all(map(valid_point, line)) for line in parts
    ):
        raise ValueError
    return parts


def parse(catalog, rows, box, now):
    try:
        info = catalog["metas"]["default"]
        stamp = info["data_processed"]
        date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if date > now:
            raise ValueError("Stale or future council data processing date")
        if (info["title"] != "Parking — Clearways" or info["publisher"] != OWNER
                or info["license"] != LICENCE or not isinstance(info["attributions"], list)
                or not info["attributions"] or not all(isinstance(a, str) for a in info["attributions"])):
            raise ValueError("Unexpected council dataset or licence")
        if not isinstance(rows, list) or not rows or len(rows) != info["records_count"]:
            raise ValueError("Empty or incomplete clearways export")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Missing or unreadable council metadata") from exc

    ids = Counter(r["objectid"] for r in rows if isinstance(r, dict) and isinstance(r.get("objectid"), str))
    matches, skipped, unknown = [], [], []
    excluded = valid = 0
    for i, row in enumerate(rows, 1):
        label = f"row {i}"
        try:
            key = row["objectid"]
            if not isinstance(key, str) or not key.isascii() or not key.isdecimal():
                raise ValueError
            label += f" (ID {key})"
            if ids[key] != 1:
                raise ValueError
            if row["category"] == "Loading Zone":
                excluded += 1
                continue
            if row["category"] != "Clearway":
                raise ValueError
            parts = lines(row["geo_shape"])
        except (KeyError, TypeError, ValueError):
            skipped.append(label)
            continue
        valid += 1
        if not any(intersects(a, b, box) for part in parts for a, b in zip(part, part[1:])):
            continue
        hours = row.get("operational_time")
        if not isinstance(hours, str) or not hours.strip() or "\ufffd" in hours or not hours.isprintable():
            hours = None
        if hours is None or hours.strip().upper() == "NO TIME DATA AVAILABLE":
            unknown.append(key)
        matches.append(dict(objectid=key, operational_time=hours, geometry=row["geo_shape"]["geometry"]))
    if not valid:
        raise ValueError("No readable clearway geometry in the export")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(attributions=info["attributions"], export_url=EXPORT, bbox=box, timezone="Australia/Brisbane",
                source_total=len(rows), clearways_checked=valid, excluded_loading_zones=excluded,
                returned=len(matches), paging_complete=True, skipped=skipped, skipped_count=len(skipped),
                unknown_hours_ids=unknown, partial=bool(skipped or unknown),
                warning="Source text only. Missing or ambiguous hours are unknown. No live sign or parking check.")
    if now - date > timedelta(days=30):
        meta["warning"] += " Stale council data. Check current signs."
    if not matches:
        meta["message"] = "No matching clearways among readable records."
    return result_envelope(matches, meta)


def lookup(box):
    options = dict(allowed_hosts={HOST}, timeout=15, max_bytes=5000000)
    return parse(nzfetch.fetch_json(URL, **options), nzfetch.fetch_json(EXPORT, **options),
                 box, datetime.now(timezone.utc))


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--bbox", required=True, type=parse_bbox, metavar="west,south,east,north")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--format", choices=["json", "geojson"])
    try:
        args = parser.parse_args(argv)
        data = lookup(args.bbox)
        if args.format == "geojson":
            features = [dict(type="Feature", geometry=r.pop("geometry"), properties=r) for r in data["results"]]
            data = geojson_envelope(features, data["meta"])
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(*m["attributions"], LICENCE, URL, "processed", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "matches among", m["clearways_checked"], "clearways in", m["source_total"],
              "export rows,", m["excluded_loading_zones"], "loading zones excluded. AEST.", m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], "Unknown hours IDs", *m["unknown_hours_ids"])
        if "message" in m:
            print(m["message"])
        for r in data["results"]:
            print(r["objectid"], r["operational_time"] or "unknown", json.dumps(r["geometry"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
