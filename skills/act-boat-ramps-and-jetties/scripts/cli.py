#!/usr/bin/env python3
"""Find ACT Government boat ramps, jetties, wharves and piers by suburb or map box."""
import html
import unicodedata
import argparse
from collections import Counter
import re
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}"
TABLES = {"ramps": ("gudg-7rih", "MINOR STRUCTURE"), "jetties": ("j7ex-4d6a", "WATERWAY STRUCTURE")}
REQUIRED = ("asset_id", "asset_type", "asset_sub_type", "asset_name", "location", "suburb", "address",
            "ownership", "maintained_by")
DIMENSIONS = ("height", "width", "length")
JETTY = ("handrail", "handrail_material") + DIMENSIONS + tuple(k + "_unit" for k in DIMENSIONS)
NOTE = ("ACT Government inventory. Other owners may be absent. Access, condition and launch rules unknown. "
        "Missing details are unknown. Handrail material alone does not establish a handrail is present.")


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


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True))


def asset(item, kind, updated):
    fields = REQUIRED + ("last_edited_date",) + (JETTY if kind == "jetties" else ())
    row = {k: item.get(k) for k in fields}
    for key, value in row.items():
        if value is None and key not in REQUIRED:
            continue
        if not isinstance(value, str) or not value.strip() or "�" in value:
            raise ValueError(f"Invalid {key}")
    if row["asset_type"] != TABLES[kind][1] or (kind == "ramps" and row["asset_sub_type"] != "BOAT RAMP"):
        raise ValueError("Unexpected asset type")
    if row["last_edited_date"]:
        edited = datetime.fromisoformat(row["last_edited_date"].replace("Z", "+00:00"))
        if edited.tzinfo is None or edited > updated:
            raise ValueError("Invalid asset edit date")
    point = item["the_geom"]
    lon, lat = point["coordinates"]
    if (point["type"] != "Point" or not isinstance(point["coordinates"], list)
            or not 148 < lon < 150 or not -36 < lat < -35):
        raise ValueError("Invalid ACT inventory point")
    row.update(longitude=lon, latitude=lat, warnings=[])
    if kind == "jetties":
        for key in DIMENSIONS:
            value, unit = row[key], row[key + "_unit"]
            if value is None and unit is None:
                continue
            if unit != "Metre" or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value or ""):
                raise ValueError(f"Unverified {key} or unit")
        if row["handrail_material"] and row["handrail"] != "WITH HANDRAIL":
            row["warnings"].append("Handrail material listed without a confirmed handrail. Presence unverified.")
    return row


def parse(kind, view, rows, now):
    columns = {c["fieldName"]: c for c in view["columns"]}
    required = REQUIRED + ("the_geom", "last_edited_date") + (JETTY if kind == "jetties" else ())
    if view["id"] != TABLES[kind][0] or not set(required) <= columns.keys():
        raise ValueError("Unexpected asset table or columns")
    stats = columns["asset_id"]["cachedContents"]
    if (not isinstance(rows, list) or len(rows) > 1000
            or int(stats["non_null"]) + int(stats["null"]) != len(rows)):
        raise ValueError("Empty, truncated or oversized inventory")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated > now:
        raise ValueError("Future inventory update")
    ids = Counter(r["asset_id"] for r in rows if isinstance(r, dict) and isinstance(r.get("asset_id"), str))
    records, skipped = [], []
    for pos, item in enumerate(rows, 1):
        key = item.get("asset_id") if isinstance(item, dict) else None
        try:
            if isinstance(key, str) and ids[key] > 1:
                raise ValueError("Duplicate asset ID")
            records.append(asset(item, kind, updated))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            skipped.append(dict(row=pos, id=key if isinstance(key, str) else None, reason=str(exc)))
    return updated, records, skipped


def term(text):
    if not plain(text):
        raise argparse.ArgumentTypeError("Supply a non-blank filter")
    return text.strip().casefold()


def matches(row, args):
    if args.suburb and plain(args.suburb) != plain(row["suburb"]):
        return False
    if args.match and not any((args.match in row[k].casefold() if k == "asset_id"
                                   else plain(args.match) in plain(row.get(k))) for k in
                              ("asset_id", "asset_name", "asset_sub_type", "location", "address")):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["longitude"] <= east and south <= row["latitude"] <= north
    return True


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=TABLES)
    parser.add_argument("--match", type=term, help="part of ID, name, location, subtype or address")
    parser.add_argument("--suburb", type=term, help="exact suburb or rural district label")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(BASE + "/d/gudg-7rih", "ACT Government")
    try:
        args = parser.parse_args(argv)
        dataset = TABLES[args.kind][0]
        url = f"{BASE}/resource/{dataset}.json?$limit=1001&$order=asset_id"
        view_url = f"{BASE}/api/views/{dataset}"
        meta.update(source_url=url, metadata_url=view_url, bbox=args.bbox,
                    licence="© Australian Capital Territory. No separate dataset licence stated.")
        view = fetch(view_url)
        time.sleep(1)
        rows = fetch(url)
        now = datetime.now(timezone.utc)
        updated, records, skipped = parse(args.kind, view, rows, now)
        found = [r for r in records if matches(r, args)]
        stale = now - updated > timedelta(days=90)
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"),
                    latest_data=updated.isoformat().replace("+00:00", "Z"),
                    total=len(rows), returned=len(found), paging_complete=True,
                    partial=bool(skipped or any(r["warnings"] for r in found)),
                    skipped_count=len(skipped), skipped=skipped,
                    stale=stale, note=("Inventory update over 90 days old. " if stale else "") + NOTE)
        if not found and skipped:
            raise ValueError("No verifiable matches in partial inventory. Check skipped rows.")
        if not rows:
            meta["note"] += " No assets listed. Current access and condition are unknown."
        elif not found:
            raise Invalid("No matching assets. Check suburb, search text or map bounds.")
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]])) for r in found], meta)
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify inventory: {exc}", meta)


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
        if m["partial"]:
            print("Partial inventory. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["asset_id"], r["asset_name"], "|", r["asset_sub_type"], "|", r["location"], "|", r["address"])
            print("  lon, lat", r["longitude"], r["latitude"], "| edited", r["last_edited_date"] or "?")
            print("  owner", r["ownership"], "| maintained by", r["maintained_by"])
            if "handrail" in r:
                print("  handrail", r["handrail"] or "?", "| material", r["handrail_material"] or "?")
                print("  metres", " | ".join(f"{key} {r[key] or '?'}" for key in DIMENSIONS))
            for warning in r["warnings"]:
                print("  Warning", warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
