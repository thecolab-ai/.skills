#!/usr/bin/env python3
"""Find Translink go card retailers listed for a service in a small map box."""
import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "Translink, Queensland Department of Transport and Main Roads"
HOST = "app.translink.com.au"
FINDER = "https://app.translink.com.au/tickets-and-fares/go-card/locations"
BASE = "https://app.translink.com.au/api/v1.0/retailer/bounds/"
SERVICES = {"buy": ("1", "Buy go card"), "top-up": ("2", "Top up go card"),
            "refund": ("4", "Refund go card"), "expiry": ("5", "Change expiry date go card")}
LICENCE = "Translink website copyright and third-party rights. No open licence assumed."
WARNING = ("Partial, undated finder results. Total coverage, stock, hours and current service "
           "availability unknown. No transaction or eligibility check.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def bbox(raw):
    parts = raw.split(",")
    if len(parts) != 4 or any(not re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{1,10})?", p) for p in parts):
        raise InputError("Expected west,south,east,north in decimal degrees (up to 10 decimal places)")
    west, south, east, north = map(Decimal, parts)
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise InputError("Invalid WGS84 bounds")
    if max(east - west, north - south) > Decimal("0.1"):
        raise InputError("Use a local map box at most 0.1 degrees wide and high")
    return west, south, east, north


def parse(rows, bounds, service, meta):
    if not isinstance(rows, list):
        raise ValueError("Expected one array of retailers")
    if not rows:
        raise ValueError("The finder returned an empty list with no count or message. Retailers in this box unknown")
    west, south, east, north = bounds
    code, label = SERVICES[service]
    seen = set()
    required = ("id", "name", "address", "latitude", "longitude", "type_id", "type_name",
                "service", "product", "service_product")
    for row in rows:
        if not isinstance(row, dict) or set(row) != set(required) or any(
                not isinstance(v, str) or not v.strip() for v in row.values()):
            raise ValueError("Changed retailer fields")
        if not row["id"].isdigit() or row["id"] in seen:
            raise ValueError("Missing or repeated retailer ID")
        seen.add(row["id"])
        if (row["product"] != "1" or row["service"] != code
                or label not in [s.strip() for s in row["service_product"].split(",")]):
            raise ValueError("Retailer service disagrees with filter")
        if not all(re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]+)?", row[k]) for k in ("latitude", "longitude")):
            raise ValueError("Invalid coordinates")
        if not (west <= Decimal(row["longitude"]) <= east and south <= Decimal(row["latitude"]) <= north):
            raise ValueError("Retailer outside requested bounds")
    meta.update(latest_data=None, finder=FINDER, service=label, bbox=list(map(float, bounds)), crs="WGS84",
                returned=len(rows), total=None, paging_complete=None, partial=True, warning=WARNING)
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=SERVICES)
    parser.add_argument("--bbox", required=True, help="west,south,east,north in WGS84 degrees")
    parser.add_argument("--format", choices=("json", "geojson"))
    parser.add_argument("--json", action="store_true")
    url = FINDER
    try:
        args = parser.parse_args(argv)
        bounds = bbox(args.bbox)
        west, south, east, north = bounds
        url = BASE + "/".join(format(x, "f") for x in (north, south, east, west))
        url += f"/1/{SERVICES[args.service][0]}?_format=json"
        rows = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True))
        data = parse(rows, bounds, args.service, provenance(url, OWNER, licence=LICENCE))
        if args.format == "geojson":
            features = []
            for row in data["results"]:
                point = [float(row["longitude"]), float(row["latitude"])]
                features.append(dict(type="Feature", properties=row, geometry=dict(type="Point", coordinates=point)))
            return dict(type="FeatureCollection", features=features, meta=data["meta"])
        return data
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        code, message = 6, f"Cannot verify go card retailer data: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {meta['source_url']}")
        print(f"{meta['returned']} listed for {meta['service']} | {meta['warning']}")
        for row in data["results"]:
            print(row["name"], row["address"], row["service_product"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
