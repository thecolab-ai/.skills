#!/usr/bin/env python3
"""Find ACT public facility assets by suburb or map box."""
import html
import re
import unicodedata
import argparse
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
TABLES = {
    "toilets": ("5ba7-2j7e", "PUBLIC TOILET", ("toilet_access", "disabled_cubicle")),
    "fountains": ("xfiz-thuk", "DRINKING FOUNTAIN", ("dog_bowl", "disabled_access")),
    "barbecues": ("qxhv-bxbv", "BARBECUE", ("hotplate_combination", "tap_at_bbq")),
}
REQUIRED = ("asset_id", "asset_type", "asset_sub_type", "asset_name", "location", "suburb",
            "address", "operational_state", "last_edited_date")
NOTE = ("Asset inventory including inactive and restricted sites. Live access and condition unknown. "
        "Missing details are unknown. Access times are Canberra local (AEST/AEDT).")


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


def parse(kind, view, rows, now):
    dataset, label, details = TABLES[kind]
    columns = {c["fieldName"]: c for c in view["columns"]}
    if view["id"] != dataset or not set((*REQUIRED, *details, "the_geom")) <= columns.keys():
        raise ValueError("Unexpected asset table or columns")
    stats = columns["asset_id"]["cachedContents"]
    if (not isinstance(rows, list) or len(rows) > 2000 or stats["null"] != "0"
            or stats["non_null"] != str(len(rows))):
        raise ValueError("Empty, truncated or oversized inventory")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated > now:
        raise ValueError("Future inventory update")
    records, seen = [], set()
    for item in rows:
        record = {key: item[key] for key in REQUIRED}
        if any(not isinstance(value, str) or not value.strip() for value in record.values()):
            raise ValueError("Missing asset field")
        if record["asset_type"] != label or record["asset_id"] in seen:
            raise ValueError("Wrong type or repeated asset")
        seen.add(record["asset_id"])
        edited = datetime.fromisoformat(record["last_edited_date"].replace("Z", "+00:00"))
        if edited.tzinfo is None or edited > updated:
            raise ValueError("Invalid asset edit date")
        point = item["the_geom"]
        lon, lat = point["coordinates"]
        if (point["type"] != "Point" or not isinstance(point["coordinates"], list)
                or not 148 < lon < 150 or not -36 < lat < -35):
            raise ValueError("Invalid ACT map point")
        record.update(longitude=lon, latitude=lat)
        for key in details:
            value = item.get(key)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"Unexpected {key}")
            record[key] = (value or "").strip() or None
        records.append(record)
    return updated, records


def matches(row, args):
    if args.suburb and plain(args.suburb) != plain(row["suburb"]):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["longitude"] <= east and south <= row["latitude"] <= north
    return True


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=TABLES)
    parser.add_argument("--suburb", help="exact suburb or rural district label")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(BASE + "/d/5ba7-2j7e", "ACT Government")
    try:
        args = parser.parse_args(argv)
        dataset = TABLES[args.kind][0]
        url = f"{BASE}/resource/{dataset}.json?$limit=2001&$order=asset_id"
        view_url = f"{BASE}/api/views/{dataset}"
        terms = "CC BY 4.0" if args.kind == "barbecues" else "No dataset-specific licence stated"
        meta.update(source_url=url, metadata_url=view_url, licence=f"© Australian Capital Territory. {terms}")
        if args.suburb is not None and not plain(args.suburb):
            raise Invalid("Supply a suburb name")
        view = fetch(view_url)
        time.sleep(1)
        rows = fetch(url)
        now = datetime.now(timezone.utc)
        updated, records = parse(args.kind, view, rows, now)
        found = [r for r in records if matches(r, args)]
        stale = now - updated > timedelta(days=90)
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"),
                    latest_data=updated.isoformat().replace("+00:00", "Z"),
                    total=len(records), returned=len(found), paging_complete=True,
                    stale=stale, note=("Inventory update over 90 days old. " if stale else "") + NOTE)
        if not records:
            meta["note"] += " No assets listed. Current access and condition are unknown."
        elif not found:
            raise Invalid("No matching assets. Check suburb spelling or map bounds.")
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
        for r in data["results"]:
            print(r["asset_id"], r["operational_state"], r["asset_name"], r["asset_sub_type"],
                  r["address"], r["location"], "| lon, lat", r["longitude"], r["latitude"])
            print("  edited", r["last_edited_date"], "|", " | ".join(
                f"{key} {value or 'unknown'}" for key, value in r.items()
                if key not in REQUIRED and key not in ("latitude", "longitude")))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
