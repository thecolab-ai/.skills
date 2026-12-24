#!/usr/bin/env python3
"""Read the latest reported measurements at City of Melbourne microclimate sensors."""
import html
import unicodedata
import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/microclimate-sensors-data/records?"
ZONE = "Australia/Melbourne"
FIELDS = {
    "airtemperature": ("°C", -50, 80), "relativehumidity": ("%", 0, 100),
    "atmosphericpressure": ("hPa", 10, 1300), "noise": ("dB", 30, 130),
    "pm25": ("µg/m³", 0, 1000), "pm10": ("µg/m³", 0, 1000),
    "minimumwinddirection": ("°", 0, 360), "averagewinddirection": ("°", 0, 360),
    "maximumwinddirection": ("°", 0, 360), "minimumwindspeed": ("m/s", 0, 60),
    "averagewindspeed": ("m/s", 0, 60), "gustwindspeed": ("m/s", 0, 60),
}
NOTE = ("Latest report times may differ by device. Stale after 30 minutes. "
        "Missing values are unknown. Outside-range readings may be unreliable.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(meta, **params):
    url = API + urlencode(dict(params, order_by="device_id", limit=100))
    meta["source_urls"].append(url)
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=200_000, same_page=True)
    rows, total = data["results"], data["total_count"]
    if ("error" in data or type(total) is not int or not 0 <= total <= 30 or not isinstance(rows, list)
            or len(rows) != total or any(not isinstance(r, dict) for r in rows)):
        raise ValueError("Empty, incomplete or unexpectedly large sensor page")
    return rows


def utc(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("Expected UTC observation time")
    return stamp


def observations(meta, now):
    zone = ZoneInfo(ZONE)
    devices = {}
    conditions = []
    for row in fetch(meta, select="device_id,max(received_at) as last_time", group_by="device_id"):
        ident, stamp = row["device_id"], utc(row["last_time"])
        if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", ident) or ident in devices
                or stamp > now + timedelta(minutes=2)):
            raise ValueError("Unexpected device ID, duplicate device or future report")
        devices[ident] = stamp
        when = stamp.isoformat().replace("+00:00", "Z")
        conditions.append(f"(device_id='{ident}' AND received_at=date'{when}')")
    if not devices:
        return [], []
    rows = fetch(meta, where=" OR ".join(conditions))
    reports = {}
    for index, row in enumerate(rows):
        ident = row["device_id"]
        stamp = utc(row["received_at"])
        if devices.get(ident) != stamp:
            raise ValueError("Unexpected reading time or device")
        published = reports.setdefault(ident, [])
        if row in published:
            raise ValueError("Repeated identical reading")
        published.append(row)
        point = row["latlong"]
        if (not isinstance(row["sensorlocation"], str) or not row["sensorlocation"].strip()
                or any(type(point[k]) not in (int, float) for k in ("lon", "lat"))
                or not (144 < point["lon"] < 146 and -39 < point["lat"] < -37)):
            raise ValueError("Invalid sensor location")
        outside = []
        for field, (_, low, high) in FIELDS.items():
            value = row[field]
            if value is None:
                continue
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"Invalid {field} reading")
            if not low <= value <= high:
                outside.append(field)
        rows[index] = dict(row, local_time=stamp.astimezone(zone).isoformat(), stale=now - stamp > timedelta(minutes=30),
                           outside_range=outside, missing=[field for field in FIELDS if row[field] is None])
    if reports.keys() != devices.keys():
        raise ValueError("Missing latest observations")
    return rows, sorted(ident for ident, published in reports.items() if len(published) > 1)


def read(argv, now=None):
    meta = provenance(API.rstrip("?"), "City of Melbourne", licence="CC BY 4.0")
    meta.update(source_urls=[], time_zone=ZONE, units={k: v[0] for k, v in FIELDS.items()}, note=NOTE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--location", type=str.strip)
        parser.add_argument("--device", type=str.strip)
        parser.add_argument("--json", action="store_true")
        add_spatial_arguments(parser)
        args = parser.parse_args(argv)
        if args.location is not None and not plain(args.location) or args.device == "":
            raise InputError("Supply a nonblank location or device")
        rows, tied_devices = observations(meta, now or datetime.now(timezone.utc))
        w, s, e, n = args.bbox or (-180, -90, 180, 90)
        selected = [r for r in rows if (not args.device or args.device.casefold() == r["device_id"].casefold())
                    and (not args.location or plain(args.location) in plain(r["sensorlocation"]))
                    and w <= r["latlong"]["lon"] <= e and s <= r["latlong"]["lat"] <= n]
        if not rows:
            meta["note"] += " No sensor readings listed. Local conditions are unknown."
        elif not selected:
            raise InputError("No matching device among the latest published sensor locations")
        if tied_devices:
            meta["note"] += " Some devices have multiple readings at the same latest timestamp. All are shown when matched."
        meta.update(total_devices=len({r["device_id"] for r in rows}), tied_latest_devices=tied_devices,
                    paging_complete=True, returned=len(selected),
                    stale_devices=sum(r["stale"] for r in selected),
                    latest_data=max((utc(r["received_at"]).isoformat() for r in selected), default=None))
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["latlong"]["lon"], r["latlong"]["lat"]]))
                                     for r in selected], meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid Melbourne microclimate data: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv or any(a.split("=")[0] == "--format" for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Melbourne | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        matched_devices = len({r["device_id"] for r in data["results"]})
        print(f"{matched_devices} of {meta['total_devices']} devices | {ZONE} | {meta['note']}")
        for r in data["results"]:
            print(r["device_id"], r["sensorlocation"], r["local_time"], "STALE" if r["stale"] else "")
            for field, unit in meta["units"].items():
                reading = "unknown" if r[field] is None else f"{r[field]} {unit}"
                print(field, reading, "OUTSIDE RANGE" if field in r["outside_range"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
