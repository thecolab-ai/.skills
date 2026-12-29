#!/usr/bin/env python3
"""Read ACT Government sports field assets."""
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
BASE = f"https://{HOST}/resource/rp3c-4qcq.json"
CORE = ("asset_id", "asset_type", "asset_sub_type", "asset_name", "location", "suburb", "address",
        "operational_state", "surface_area", "surface_area_unit", ":updated_at")
EXTRAS = ("field_number", "sportsground_number", "field_overlap", "surface_material",
          "length", "length_unit", "width", "width_unit", "last_edited_date",
          "ownership", "maintained_by", "leased")
NOTE = ("Fields may overlap. Inventory only. Access, availability and closures unknown. "
        "Missing dimensions, numbers and edit dates are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=25, max_bytes=12000000,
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


def endpoint(select, box, rows=False):
    params = {"$select": select}
    if box:
        w, s, e, n = box
        ring = f"{w} {s},{e} {s},{e} {n},{w} {n},{w} {s}"
        params["$where"] = f"intersects(the_geom,'POLYGON (({ring}))')"
    if rows:
        params.update({"$limit": 2001, "$order": "asset_id"})
    return BASE + "?" + urlencode(params)


def stamp(text, now):
    if not isinstance(text, str):
        raise ValueError("Missing or invalid asset timestamp")
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None or value > now:
        raise ValueError("Invalid asset timestamp")
    return value


def validate_geometry(geom):
    if geom["type"] != "MultiPolygon" or not geom["coordinates"]:
        raise ValueError("Expected sports field polygons")
    for polygon in geom["coordinates"]:
        if not polygon:
            raise ValueError("Empty sports field polygon")
        for ring in polygon:
            if len(ring) < 4 or ring[0] != ring[-1] or any(
                    not (148 < x < 150 and -36 < y < -35) for x, y in ring):
                raise ValueError("Invalid ACT polygon ring")


def field_record(row, now, geo):
    if (row["asset_type"] != "SPORTS FIELD"
            or any(not isinstance(row[k], str) or not row[k].strip() for k in CORE)):
        raise ValueError("Missing field attributes")
    if any(row.get(k) is not None and not isinstance(row[k], str) for k in EXTRAS):
        raise ValueError("Invalid field attributes")
    record = {k: row.get(k) or None for k in CORE + EXTRAS}
    record["portal_update"] = record.pop(":updated_at")
    if record["last_edited_date"]:
        stamp(record["last_edited_date"], now)
    for key, unit in (("surface_area", "Square Metre"), ("length", "Metre"), ("width", "Metre")):
        value, label = record[key], record[key + "_unit"]
        if value is None and label is None and key != "surface_area":
            continue
        if label != unit or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError("Invalid dimension or unit")
    if geo:
        validate_geometry(row["the_geom"])
        record["the_geom"] = row["the_geom"]
    return record


def parse(rows, summary, now, geo):
    if not isinstance(summary, dict) or set(summary) != {"count", "max_updated_at"}:
        raise ValueError("Unexpected inventory summary")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2000 or summary["count"] != str(len(rows)):
        raise ValueError("Incomplete or oversized inventory")
    updated = stamp(summary["max_updated_at"], now)
    ids = Counter(r["asset_id"] for r in rows if isinstance(r, dict) and isinstance(r.get("asset_id"), str))
    records, skipped, timestamps = [], [], []
    for index, row in enumerate(rows, 1):
        key = row.get("asset_id") if isinstance(row, dict) else None
        label = key if isinstance(key, str) and key.strip() else f"row {index}"
        try:
            timestamps.append(stamp(row[":updated_at"], now))
            if ids[key] > 1:
                raise ValueError("Repeated asset ID")
            records.append(field_record(row, now, geo))
        except (ValueError, KeyError, TypeError, IndexError, OverflowError):
            skipped.append(label)
    if not timestamps or max(timestamps) != updated:
        raise ValueError("Snapshot changed")
    return records, updated, skipped


def term(text):
    if not plain(text):
        raise argparse.ArgumentTypeError("Supply a non-blank filter")
    return plain(text)


def sport_name(text):
    name = term(text)
    return {"afl": "australian rules", "cricket pitches": "cricket pitch"}.get(name, name)


def matches(row, args):
    return ((not args.suburb or args.suburb == plain(row["suburb"]))
            and (not args.field or args.field == (row["field_number"] or "").casefold())
            and (not args.sport or args.sport in plain(row["asset_sub_type"]))
            and (not args.ground or args.ground in plain(row["location"])))


def field_number(text):
    if not text.strip():
        raise argparse.ArgumentTypeError("Supply a non-blank filter")
    return text.strip().casefold()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", type=term, help="exact suburb")
    parser.add_argument("--field", type=field_number, help="exact field number")
    parser.add_argument("--sport", type=sport_name, help="part of asset subtype, AFL or cricket pitches")
    parser.add_argument("--ground", type=term, help="part of location")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(BASE, "ACT Government", licence="© Australian Capital Territory. No separate dataset licence stated.")
    try:
        args = parser.parse_args(argv)
        geo = args.format == "geojson"
        fields = CORE + EXTRAS + (("the_geom",) if geo else ())
        url = endpoint(",".join(fields), args.bbox, True)
        meta.update(source_url=url, bbox=args.bbox)
        summary, = fetch(endpoint("count(*),max(:updated_at)", args.bbox))
        time.sleep(1)
        rows = fetch(url)
        if rows == [] and summary in ({"count": "0"}, {"count": "0", "max_updated_at": None}):
            meta.update(latest_data=None, total=0, returned=0, paging_complete=True, note="No fields listed. Access and closures are unknown. " + NOTE)
            return (geojson_envelope if geo else result_envelope)([], meta)
        now = datetime.now(timezone.utc)
        records, updated, skipped = parse(rows, summary, now, geo)
        found = [record for record in records if matches(record, args)]
        # Some grounds publish both spellings. Preserve literal matches first.
        if not found and args.ground:
            singular = re.sub(r"\bplaying fields\b", "playing field", args.ground)
            if singular != args.ground:
                args.ground = singular
                found = [record for record in records if matches(record, args)]
        stale = now - updated > timedelta(days=90)
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), latest_data=summary["max_updated_at"],
                    total=len(rows), returned=len(found), paging_complete=True, stale=stale,
                    note=("Latest selected inventory update over 90 days old. " if stale else "") + NOTE)
        if skipped:
            warning = f"Skipped {len(skipped)} inventory rows: {', '.join(skipped)}."
            meta.update(skipped=len(skipped), skipped_ids=skipped, note=meta["note"] + " " + warning)
            if not found:
                raise ValueError("Cannot verify selection. " + warning)
        if not found:
            raise Invalid("No matching assets. Check suburb, field number, ground and sport.")
        if geo:
            features = [dict(type="Feature", geometry=r.pop("the_geom"), properties=r) for r in found]
            return geojson_envelope(features, meta)
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify sports fields: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']}/{m['total']} assets | {m['note']}")
        print(m["licence"], m["source_url"], "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        for r in data["results"]:
            print(r["asset_id"], r["operational_state"], r["location"], r["asset_sub_type"], r["address"])
            print("  ownership", r["ownership"] or "?", "| maintained by", r["maintained_by"] or "?",
                  "| lease label", r["leased"] or "?")
            print("  field", r["field_number"] or "?", r["surface_material"] or "?",
                  "| length (m)", r["length"] or "?", "| width (m)", r["width"] or "?",
                  "| area (m²)", r["surface_area"], "| overlap", r["field_overlap"] or "?",
                  "| edited", r["last_edited_date"] or "?", "| portal", r["portal_update"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
