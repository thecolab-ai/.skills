#!/usr/bin/env python3
"""Read Access Canberra's public authorised inspection station directory."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
DATASET = "urej-vanz"
URL = f"https://{HOST}/resource/{DATASET}.json?$select=*,%3Aupdated_at&$limit=501"
METADATA = f"https://{HOST}/api/views/{DATASET}.json"
OWNER = "Access Canberra"
LICENCE = "© Australian Capital Territory. CC BY 4.0. Selected, filtered and reformatted."
NOTICE = ("Monthly directory only. Vehicle eligibility and availability unknown. Published map points "
          "can disagree with the address. Map searches use those points and may omit nearby stations.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)


def roster(view, now):
    if view["id"] != DATASET or view["license"]["name"] != "Creative Commons Attribution 4.0 International":
        raise ValueError("Unexpected dataset or licence")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if not -timedelta(minutes=5) <= now - updated <= timedelta(days=45):
        raise ValueError("Stale or future monthly directory")
    columns = {c["fieldName"]: c.get("cachedContents") for c in view["columns"]}
    names = columns["authorised_inspection_station"]
    total = int(names["non_null"])
    if int(names["null"]) or not 1 <= total <= 500 or int(columns["address"]["non_null"]) != total:
        raise ValueError("Missing or unexpected station count")
    return total, updated


def field(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing station {key}")
    return value.strip()


def parse(data, total, now):
    if not isinstance(data, list) or len(data) != total:
        raise ValueError("Station count disagrees with dataset metadata")
    seen = set()
    rows = []
    for record in data:
        name = field(record, "authorised_inspection_station")
        address = field(record, "address")
        district = field(record, "district")
        identity = (name.casefold(), address.casefold())
        if identity in seen:
            raise ValueError("Repeated station")
        seen.add(identity)
        lat, lon = float(record["latitude"]), float(record["longitude"])
        location = record["location"]
        if (not -36 <= lat <= -35 or not 148 <= lon <= 150
                or lat != float(location["latitude"]) or lon != float(location["longitude"])):
            raise ValueError("Invalid or inconsistent map point")
        phone = record.get("telephone")
        if phone is not None and not isinstance(phone, str):
            raise ValueError("Unexpected telephone field")
        stamp = field(record, ":updated_at")
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if updated.tzinfo is None or updated > now + timedelta(minutes=5):
            raise ValueError("Invalid row update time")
        rows.append(dict(name=name, address=address, district=district, telephone=(phone or "").strip() or None,
                         longitude=lon, latitude=lat, row_updated=stamp))
    return sorted(rows, key=lambda row: (row["district"], row["name"].casefold(), row["address"]))


def matches(row, args):
    if args.district and args.district.strip().casefold() != row["district"].casefold():
        return False
    if args.match and not any(args.match.strip().casefold() in row[key].casefold() for key in ("name", "address")):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["longitude"] <= east and south <= row["latitude"] <= north
    return True


def feature(row):
    return dict(type="Feature", properties=row, geometry=dict(type="Point",
                coordinates=[row["longitude"], row["latitude"]]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--match", help="part of a business name or address")
    parser.add_argument("--district", help="full district name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(metadata_url=METADATA, notice=NOTICE)
    try:
        args = parser.parse_args(argv)
        if any(value is not None and not value.strip() for value in (args.match, args.district)):
            raise InputError("Supply a non-blank district or search term")
        if not (args.match or args.district or args.bbox):
            raise InputError("Supply --match, --district or --bbox")
        total, updated = roster(fetch(METADATA), datetime.now(timezone.utc))
        meta.update(directory_total=total, latest_data=updated.isoformat().replace("+00:00", "Z"))
        time.sleep(1)
        data = fetch(URL)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        filtered = [row for row in parse(data, total, now) if matches(row, args)]
        meta.update(matched=len(filtered), paging_complete=True)
        if not filtered:
            raise InputError("No matching station for these filters. Check district, spelling or map box.")
        if args.format == "geojson":
            payload = geojson_envelope([feature(r) for r in filtered], meta)
        else:
            payload = result_envelope(filtered, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError) as exc:
        payload = error_envelope(6, f"Cannot verify station directory: {exc}", meta)
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {URL}\n{LICENCE}\nUpdated {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{len(filtered)} of {total} stations · {NOTICE}")
        for row in filtered:
            print(f"{row['name']} · {row['district']} · {row['address']} · {row['telephone'] or 'Phone unknown'}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
