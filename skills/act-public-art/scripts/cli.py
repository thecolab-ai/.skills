#!/usr/bin/env python3
"""Find ACT Government public artwork records by suburb or map box."""
import html
import re
import unicodedata
import argparse
from collections import Counter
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
DATASET = "a69k-qah8"
REQUIRED = ("asset_id", "asset_type", "asset_sub_type", "asset_name", "location", "suburb", "address",
            "operational_state", "last_edited_date")
OPTIONAL = ("artist", "description", "material")
NOTE = ("ACT City Services and Parks asset inventory. Other owners may be absent. "
        "Asset names can repeat. Unknown credits are not inferred. "
        "Live access, condition and permission to paint are unknown.")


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


def asset(item, updated):
    row = {k: item.get(k) for k in REQUIRED + OPTIONAL}
    for key, value in row.items():
        if key in OPTIONAL and (value is None or value == ""):
            row[key] = None
            continue
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"Invalid {key}")
        row[key] = value.strip()
    if row["asset_type"] != "ARTWORK":
        raise ValueError("Unexpected asset type")
    if row["artist"] in ("NA", "N/A"):
        row["artist"] = None
    edited = datetime.fromisoformat(row["last_edited_date"].replace("Z", "+00:00"))
    if edited.tzinfo is None or edited > updated:
        raise ValueError("Invalid asset edit date")
    point = item["the_geom"]
    lon, lat = point["coordinates"]
    if (point["type"] != "Point" or not isinstance(point["coordinates"], list)
            or not 148 < lon < 150 or not -36 < lat < -35):
        raise ValueError("Invalid ACT inventory point")
    row.update(longitude=lon, latitude=lat)
    return row


def parse(view, rows, now):
    columns = {c["fieldName"]: c for c in view["columns"]}
    required = REQUIRED + OPTIONAL + ("the_geom",)
    if view["id"] != DATASET or not set(required) <= columns.keys():
        raise ValueError("Unexpected artwork table or columns")
    stats = columns["asset_id"]["cachedContents"]
    if (not isinstance(rows, list) or len(rows) > 2000
            or int(stats["non_null"]) + int(stats["null"]) != len(rows)):
        raise ValueError("Empty, truncated or oversized inventory")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated > now:
        raise ValueError("Future inventory update")
    ids = Counter(r["asset_id"].strip() for r in rows if isinstance(r, dict) and isinstance(r.get("asset_id"), str))
    records, skipped = [], []
    for pos, item in enumerate(rows, 1):
        key = item.get("asset_id") if isinstance(item, dict) else None
        try:
            if isinstance(key, str) and ids[key.strip()] > 1:
                raise ValueError("Duplicate asset ID")
            records.append(asset(item, updated))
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
    fields = ("asset_id", "asset_name", "asset_type", "asset_sub_type", "location", "address") + OPTIONAL
    if args.match and not any((args.match in row[k].casefold() if k == "asset_id"
                                   else plain(args.match) in plain(row.get(k))) for k in fields):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["longitude"] <= east and south <= row["latitude"] <= north
    return True


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--match", type=term, help="text in ID, name, location, type, address, credit, description or material")
    parser.add_argument("--suburb", type=term, help="exact suburb or rural district label")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(f"{BASE}/d/{DATASET}", "ACT Government")
    try:
        args = parser.parse_args(argv)
        url = f"{BASE}/resource/{DATASET}.json?$limit=2001&$order=asset_id"
        view_url = f"{BASE}/api/views/{DATASET}"
        meta.update(source_url=url, metadata_url=view_url, bbox=args.bbox,
                    licence="© Australian Capital Territory. CC BY 4.0. Filtered and reformatted.")
        view = fetch(view_url)
        time.sleep(1)
        rows = fetch(url)
        now = datetime.now(timezone.utc)
        updated, records, skipped = parse(view, rows, now)
        found = [r for r in records if matches(r, args)]
        stale = now - updated > timedelta(days=90)
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"),
                    latest_data=updated.isoformat().replace("+00:00", "Z"),
                    total=len(rows), returned=len(found), paging_complete=True,
                    partial=bool(skipped),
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
            print(r["asset_id"], r["asset_name"], r["asset_sub_type"], r["operational_state"], sep=" | ")
            print("  ", r["location"], r["address"], "| lon, lat", r["longitude"], r["latitude"])
            print("  artist", r["artist"] or "unknown", "| material", r["material"] or "unknown",
                  "| description", r["description"] or "unknown", "| edited", r["last_edited_date"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
