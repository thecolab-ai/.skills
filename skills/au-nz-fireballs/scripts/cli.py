#!/usr/bin/env python3
"""Read historical NASA/JPL fireball detections near Australia and New Zealand."""
import argparse
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://ssd-api.jpl.nasa.gov/fireball.api"
OWNER = "NASA/JPL Center for Near Earth Object Studies"
UA = "TheColab-au-nz-fireballs/1.0 (+https://github.com/thecolab-ai/.skills/issues)"
FIELDS = ["date", "energy", "impact-e", "lat", "lat-dir", "lon", "lon-dir", "alt", "vel"]
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "thecolab" / "fireballs.json"
NOTE = ("Historical US Government sensor reports. Incomplete, delayed and subject to revision. "
        "Only events with reported positions can match. Includes ocean and neighbouring countries.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv, year):
    parser = Parser(description=__doc__, allow_abbrev=False)
    add_spatial_arguments(parser)
    parser.add_argument("--year", type=int, help="filter by UTC year of peak brightness")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.year is not None and not 1988 <= args.year <= year:
        raise InputError(f"Supply a UTC year from 1988 through {year}")
    if args.bbox:
        w, s, e, n = args.bbox
        if not (-57 <= s < n <= -10 and (110 <= w < e <= 180 or -180 <= w < e <= -175)):
            raise InputError("Box must lie within 110°E east to 175°W, 57°S to 10°S. Split at the date line.")
    return args


def cached(now):
    try:
        item = json.loads(CACHE.read_text())
        stamp = datetime.fromisoformat(item["retrieved_at"].replace("Z", "+00:00"))
        if item.get("source_url") == URL and timedelta(0) <= now - stamp < timedelta(days=1):
            return item
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return None


def save(item):
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", dir=CACHE.parent, delete=False) as out:
            json.dump(item, out)
        Path(out.name).replace(CACHE)
    except OSError:
        if "out" in locals():
            Path(out.name).unlink(missing_ok=True)


def number(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or not math.isfinite(float(value)) or float(value) < 0:
        raise ValueError("Invalid numeric field")
    return float(value)


def parse(item, args, now):
    data = item["payload"]
    signature = {"source": "NASA/JPL Fireball Data API", "version": "1.2"}
    # A verified zero-count response omits both fields and data.
    if data == {"signature": signature, "count": "0"}:
        rows = []
    else:
        if not isinstance(data, dict) or set(data) != {"signature", "count", "fields", "data"}:
            raise ValueError("Unexpected Fireball API response")
        rows = data["data"]
        if (data["signature"] != signature or data["fields"] != FIELDS
                or not isinstance(rows, list) or not rows or data["count"] != str(len(rows))):
            raise ValueError("Missing or changed Fireball API version, fields or count")
    results, skipped, dates = [], [], set()
    unlocated = 0
    for index, row in enumerate(rows):
        stamp = None
        try:
            if not isinstance(row, list) or len(row) != len(FIELDS):
                raise ValueError("Wrong number of fields")
            raw, energy, impact, lat, ns, lon, ew, alt, speed = row
            stamp = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            if stamp > now or stamp in dates:
                raise ValueError("Future or duplicate peak time")
            dates.add(stamp)
            if all(v is None for v in (lat, ns, lon, ew)):
                unlocated += 1
                continue
            x, y = number(lon), number(lat)
            if ew not in ("E", "W") or ns not in ("N", "S") or x > 180 or y > 90:
                raise ValueError("Invalid position")
            if ew == "W":
                x = -x
            if ns == "S":
                y = -y
            if not (-57 <= y <= -10 and (x >= 110 or x <= -175)):
                continue
            if args.year and stamp.year != args.year:
                continue
            if args.bbox:
                w, s, e, n = args.bbox
                if abs(x) == 180:
                    x = 180 if w > 0 else -180
                if not (w <= x <= e and s <= y <= n):
                    continue
            results.append(dict(peak_utc=stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                longitude=x, latitude=y, radiated_energy_1e10_j=number(energy),
                                impact_energy_kt=number(impact), altitude_km=number(alt, True),
                                speed_km_s=number(speed, True)))
        except (ValueError, TypeError) as exc:
            skipped.append(dict(index=index, peak_utc=stamp.isoformat() if stamp else None, reason=str(exc)))
    if rows and (not dates or len(skipped) + unlocated == len(rows)):
        raise ValueError("Catalogue has no usable positions")
    results.sort(key=lambda r: r["peak_utc"], reverse=True)
    meta = provenance(URL, OWNER, retrieved_at=item["retrieved_at"],
                      latest_data=max(dates).strftime("%Y-%m-%dT%H:%M:%SZ") if dates else None)
    meta.update(year=args.year, bbox=args.bbox, catalogue_count=len(rows), unlocated_count=unlocated,
                returned=len(results), total=len(results), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=NOTE)
    if not rows:
        meta["warning"] = "No reports listed. Event occurrence unknown. " + NOTE
    elif max(dates) < now - timedelta(days=365):
        meta["warning"] += " Newest global peak is over 365 days old."
    if not results and any(not args.year or not row["peak_utc"] or
                           row["peak_utc"].startswith(str(args.year)) for row in skipped):
        return error_envelope(6, "Skipped records prevent verification of this search", meta)
    if not results:
        meta["message"] = "No matching located reports in the available catalogue"
    if args.format == "geojson":
        return geojson_envelope([
            dict(type="Feature", properties=r,
                 geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
            for r in results], meta)
    return result_envelope(results, meta)


def query(argv):
    now = datetime.now(timezone.utc)
    try:
        args = arguments(argv, now.year)
        item = cached(now)
        if item:
            return parse(item, args, now)
        raw, _, final = nzfetch.fetch_bytes(
            URL, timeout=12, max_bytes=2000000, browser_headers=False,
            headers={"User-Agent": UA}, allowed_hosts={"ssd-api.jpl.nasa.gov"},
            expect_json=True, accept="application/json,*/*")
        if final.split("#", 1)[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirect changed the requested source")
        payload = json.loads(raw.decode("utf-8"))
        item = dict(payload=payload, source_url=URL, retrieved_at=datetime.now(timezone.utc).isoformat())
        result = parse(item, args, now)
        save(item)
        return result
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (KeyError, ValueError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify JPL catalogue: {exc}", provenance(URL, OWNER))


def main(argv):
    data = query(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("NASA/JPL | {total} matches | global catalogue {catalogue_count} | "
              "without positions {unlocated_count} | newest global peak {latest_data}".format(**{"latest_data": "unknown", **meta}))
        print(meta["warning"])
        if meta["partial"]:
            print("Partial results, skipped", meta["skipped_count"], meta["skipped"])
        print(meta.get("message", "Peak UTC | Lon | Lat | Radiated (10^10 J) | Impact (kt) | Height (km) | Speed (km/s)"))
        for row in data["results"]:
            print(*("unknown" if value is None else value for value in row.values()), sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
