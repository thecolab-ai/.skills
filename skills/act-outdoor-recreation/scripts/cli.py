#!/usr/bin/env python3
"""Read ACT Government outdoor fitness, court and skate assets."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
SETS = {"fitness": ("282t-gecx", "FITNESS SITE", ("circuit_name", "surface_type")),
        "courts": ("5cig-mny9", "RECREATION COURT", ("court_type", "surface_type", "operational_state")),
        "skate": ("t3yg-hg45", "SKATE PARK", ("category",))}
CORE = ("asset_id", "asset_type", "asset_sub_type", "asset_name", "location", "suburb", "address", ":updated_at")
NOTE = "Inventory only. Access, availability and closures unknown. Null attributes are unknown."
BAD_DATA = (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=25, max_bytes=4000000,
                                        expect_json=True, accept="application/json,*/*")
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or query")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def endpoint(kind, select, box, rows=False):
    params = {"$select": select}
    if box:
        w, s, e, n = box
        ring = f"{w} {s},{e} {s},{e} {n},{w} {n},{w} {s}"
        params["$where"] = f"intersects(the_geom,'POLYGON (({ring}))')"
    if rows:
        params.update({"$limit": 1001, "$order": "asset_id"})
    return f"https://{HOST}/resource/{SETS[kind][0]}.json" + "?" + urlencode(params)


def stamp(text, now):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None or value > now:
        raise ValueError("Invalid asset timestamp")
    return value


def valid_point(pair):
    return isinstance(pair, list) and len(pair) == 2 and 148 < pair[0] < 150 and -36 < pair[1] < -35


def check_geometry(geom, kind):
    coords = geom["coordinates"]
    if kind == "fitness":
        if geom["type"] != "Point" or not valid_point(coords):
            raise ValueError("Invalid ACT point")
        return
    if geom["type"] != "MultiPolygon" or not isinstance(coords, list) or not coords:
        raise ValueError("Expected ACT polygons")
    for polygon in coords:
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("Empty polygon")
        for ring in polygon:
            if len(ring) < 4 or ring[0] != ring[-1] or not all(map(valid_point, ring)):
                raise ValueError("Invalid polygon ring")


def asset(row, kind, updated, geo):
    _, expected, extra = SETS[kind]
    record = {key: row.get(key) for key in CORE + extra + ("last_edited_date", "ownership", "maintained_by")}
    for key, value in record.items():
        if key in ("ownership", "maintained_by") and isinstance(value, str) and not value.strip():
            record[key] = None
            continue
        if value is None and key not in CORE:
            continue
        if not isinstance(value, str) or not value.strip() or "�" in value:
            raise ValueError(f"Invalid {key}")
    if record["asset_type"] != expected:
        raise ValueError("Unexpected asset type")
    record["portal_update"] = record.pop(":updated_at")
    stamp(record["portal_update"], updated)
    if record["last_edited_date"]:
        stamp(record["last_edited_date"], updated)
    geom = row["the_geom"]
    check_geometry(geom, kind)
    if kind == "fitness":
        record["longitude"], record["latitude"] = geom["coordinates"]
    else:
        if row["surface_area_unit"] != "Square Metre" or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", row["surface_area"]):
            raise ValueError("Invalid area or unit")
        record.update(surface_area=row["surface_area"], surface_area_unit=row["surface_area_unit"])
    if geo:
        record["the_geom"] = geom
    return record


def parse(rows, summary, now, kind, geo):
    if rows == [] and summary == {"count": "0"}:
        return [], [], None
    if not isinstance(summary, dict) or set(summary) != {"count", "max_updated_at"}:
        raise ValueError("Unexpected inventory summary")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000 or summary["count"] != str(len(rows)):
        raise ValueError("Incomplete or oversized inventory")
    updated = stamp(summary["max_updated_at"], now)
    ids = Counter(r["asset_id"] for r in rows if isinstance(r, dict) and isinstance(r.get("asset_id"), str))
    records, skipped = [], []
    for index, row in enumerate(rows, 1):
        key = row.get("asset_id") if isinstance(row, dict) else None
        try:
            if isinstance(key, str) and ids[key] > 1:
                raise ValueError("Duplicate asset ID")
            records.append(asset(row, kind, updated, geo))
        except BAD_DATA as exc:
            name = row.get("asset_name") if isinstance(row, dict) else None
            skipped.append({"row": index, "id": key if isinstance(key, str) else None,
                            "name": name if isinstance(name, str) else None, "reason": str(exc)})
    if not skipped and max(stamp(r["portal_update"], now) for r in records) != updated:
        raise ValueError("Snapshot changed")
    return records, skipped, updated


def matches(row, args):
    if args.suburb and args.suburb != plain(row["suburb"]):
        return False
    if not args.match:
        return True
    fields = ("asset_name", "location", "address", "circuit_name", "surface_type", "category")
    if any(args.match in plain(row.get(key)) for key in fields):
        return True
    # The portal uses both CHINUP BAR and PULL UPS. Allow joined or split
    # spellings in equipment types and IDs without joining words in addresses.
    compact = args.match.replace(" ", "")
    return any(compact in plain(row.get(key)).replace(" ", "")
               for key in ("asset_id", "asset_sub_type", "court_type"))


def term(text):
    text = plain(text)
    if not text:
        raise argparse.ArgumentTypeError("Supply a non-blank filter")
    return text


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", type=term, help="exact suburb")
    parser.add_argument("kind", choices=SETS)
    parser.add_argument("--match", type=term, help="part of ID, name, location, address, circuit, type, surface or category")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(f"https://{HOST}/", "ACT Government", licence="© Australian Capital Territory. No separate dataset licence stated.")
    try:
        args = parser.parse_args(argv)
        geo = args.format == "geojson"
        url = endpoint(args.kind, "*,:updated_at", args.bbox, True)
        meta.update(source_url=url, bbox=args.bbox, inventory=args.kind)
        summary, = fetch(endpoint(args.kind, "count(*),max(:updated_at)", args.bbox))
        time.sleep(1)
        rows = fetch(url)
        now = datetime.now(timezone.utc)
        records, skipped, updated = parse(rows, summary, now, args.kind, geo)
        found = [record for record in records if matches(record, args)]
        stale = updated is not None and now - updated > timedelta(days=90)
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), latest_data=summary.get("max_updated_at"),
                    total=len(rows), returned=len(found), paging_complete=True, stale=stale, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped,
                    note=("Latest selected inventory update over 90 days old. " if stale else "") + NOTE)
        if not found and skipped:
            raise ValueError("No verifiable matches in partial inventory. Check skipped rows.")
        if not rows:
            meta["note"] += " No assets listed. Availability unknown."
        elif not found:
            raise Invalid("No matching assets. Check suburb and search text.")
        if geo:
            features = [dict(type="Feature", geometry=r.pop("the_geom"), properties=r) for r in found]
            return geojson_envelope(features, meta)
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except BAD_DATA as exc:
        return error_envelope(6, f"Cannot verify outdoor assets: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("partial"):
            print("Skipped", m["skipped_count"], m["skipped"], file=sys.stderr)
    else:
        print(f"{m['returned']}/{m['total']} assets | {m['note']}")
        print(m["licence"], m["source_url"], "updated", m["latest_data"] or "unknown", "retrieved", m["retrieved_at"])
        if m["partial"]:
            print("Partial inventory. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["asset_id"], r["asset_name"], "|", r["asset_sub_type"], "|", r["location"], "|", r["address"])
            if "longitude" in r:
                print("  lon, lat", r["longitude"], r["latitude"], "| circuit", r["circuit_name"] or "?")
            else:
                print("  area (m²)", r["surface_area"])
            for key in SETS[m["inventory"]][2]:
                if key != "circuit_name":
                    print(" ", key, r[key] or "?")
            print("  owner", r["ownership"] or "?", "| maintained by", r["maintained_by"] or "?")
            print("  edited", r["last_edited_date"] or "?", "| portal", r["portal_update"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
