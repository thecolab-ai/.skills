#!/usr/bin/env python3
"""Read TasNetworks' current outage list, including maintenance notices."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.tasnetworks.com.au/api/odata/GetPowerOutages"
BOARD = "https://www.tasnetworks.com.au/outages"
WARNING = ("Freshness unknown. Areas are approximate. A check-back time is not a restoration time. "
           "Coverage of individual properties is unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def centre(wkt):
    if wkt is None:
        return None
    match = re.fullmatch(r"POINT\s*\(([\d.]+)\s+(-[\d.]+)\)", str(wkt).strip())
    if not match:
        raise ValueError("Unexpected outage centre format")
    lon, lat = map(float, match.groups())
    if not (143 <= lon <= 149 and -44 <= lat <= -39):
        raise ValueError("Unexpected coordinates for Tasmania")
    return {"type": "Point", "coordinates": [lon, lat]}


def timestamp(value):
    # %f accepts 1–6 digits, including on Python 3.10. Keep display values untouched.
    fmt = "%Y-%m-%dT%H:%M:%S" + (".%f" if "." in value else "") + "%z"
    return datetime.strptime(value, fmt)


def parse(data):
    if not isinstance(data, list) or not data:
        raise ValueError("No verifiable outage records. Service status unknown.")
    rows = {}
    fields = ("reason", "affectedAreas", "affectedRegions", "postcodes", "customersAffected",
              "createdOn", "modifiedOn", "estimatedTimeOfRestoration")
    for item in data:
        key = item["messageId"]
        if type(key) is not int or key <= 0 or key in rows:
            raise ValueError("Missing or repeated message ID")
        if any(not isinstance(item[f], str) or not item[f].strip() for f in fields):
            raise ValueError("Missing outage field")
        row = {f: item[f].strip() for f in fields}
        if timestamp(row["modifiedOn"]) < timestamp(row["createdOn"]):
            raise ValueError("Outage update predates creation")
        if not re.fullmatch(r"[0-9]{4}(?:\s*,\s*[0-9]{4})*", row["postcodes"]):
            raise ValueError("Unexpected postcode list")
        # The map's sortValue can be zero when the number affected is unknown.
        count = row["customersAffected"]
        row.update(messageId=key, geometry=centre(item["outageCentroid_WKT"]),
                   customer_count=int(count) if re.fullmatch("[0-9]+", count) else None)
        rows[key] = row
    return list(rows.values())


def select(rows, args, meta):
    if args.area:
        area = args.area.strip().casefold()
        rows = [r for r in rows if any(area in r[k].casefold() for k in ("affectedAreas", "affectedRegions"))]
    if args.postcode:
        rows = [r for r in rows if args.postcode in [p.strip() for p in r["postcodes"].split(",")]]
    missing = sum(r["geometry"] is None for r in rows)
    meta.update(missing_centres=missing, spatially_excluded_unknown=missing if args.bbox else 0)
    if args.bbox:
        west, south, east, north = args.bbox
        rows = [r for r in rows if r["geometry"]
                and west <= r["geometry"]["coordinates"][0] <= east
                and south <= r["geometry"]["coordinates"][1] <= north]
    if not rows:
        raise InputError("No matching notices. Service status unknown.")
    meta["returned"] = len(rows)
    return rows


def display(rows, meta):
    print(f"TasNetworks | {len(rows)} of {meta['listed']} notices | Australia/Hobart")
    print(WARNING)
    if meta["spatially_excluded_unknown"]:
        print(f"Excluded {meta['missing_centres']} notices without centres.")
    for row in rows:
        print(f"\n#{row['messageId']} {row['affectedRegions']} | {row['affectedAreas']} ({row['postcodes']})")
        print(f"{row['reason']} | Customers affected: {row['customersAffected']}")
        print(f"Estimated restoration: {row['estimatedTimeOfRestoration']}")
        print(f"Notice created {row['createdOn']} | Updated {row['modifiedOn']}")
    print(URL, meta["retrieved_at"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="suburb or region substring")
    parser.add_argument("--postcode", help="one four-digit postcode")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    meta = provenance(URL, "TasNetworks", licence="Copyright TasNetworks")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.area is not None and not args.area.strip():
            raise InputError("Specify a non-empty area")
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise InputError("Expected a four-digit postcode")
        data = nzfetch.fetch_json(URL, timeout=10, allowed_hosts={"www.tasnetworks.com.au"}, max_bytes=4_000_000)
        rows = parse(data)
        meta = provenance(URL, "TasNetworks", licence="Copyright TasNetworks",
                          latest_data=max((r["modifiedOn"] for r in rows), key=timestamp))
        meta.update(board=BOARD, listed=len(rows), paging_complete=True,
                    timezone="Australia/Hobart", warning=WARNING)
        rows = select(rows, args, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"Invalid TasNetworks feed: {exc}"
    else:
        if args.format == "geojson":
            features = [{"type": "Feature", "geometry": row.pop("geometry"), "properties": row} for row in rows]
            print(json.dumps(geojson_envelope(features, meta)))
        elif machine:
            print(json.dumps(result_envelope(rows, meta)))
        else:
            display(rows, meta)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
        if meta.get("spatially_excluded_unknown"):
            print(f"Excluded {meta['missing_centres']} notices without centres.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
