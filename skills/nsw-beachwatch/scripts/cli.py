#!/usr/bin/env python3
"""Read NSW Beachwatch pollution forecasts and dated water quality sample ratings."""
import argparse
from datetime import datetime, time, timezone
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://api.beachwatch.nsw.gov.au/public/sites/geojson"
OWNER = "NSW Beachwatch"
LICENCE = "© NSW Department of Planning and Environment, CC BY 4.0 subject to exemptions"
SCOPE = ("Pollution forecasts are predictions. Samples describe the observation date only. "
         "Swimming safety is unknown. Dates use Australia/Sydney.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def timestamp(value):
    # The feed uses seven fractional digits. Python 3.10 accepts six.
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)", value):
        raise ValueError("Expected a date and time with a UTC offset")
    text = re.sub(r"\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), value)
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def parse_feed(data, now):
    if (data["type"] != "FeatureCollection" or not isinstance(data["features"], list)
            or not data["features"] or data.get("next") or data.get("links")
            or data.get("numberMatched", len(data["features"])) != len(data["features"])):
        raise ValueError("Empty, paginated or incomplete Beachwatch collection")
    local = now.astimezone(ZoneInfo("Australia/Sydney"))
    # Allow 30 minutes for the scheduled 06:00 and 13:30 updates.
    cutoff = time.min
    if local.time() >= time(14):
        cutoff = time(13, 30)
    elif local.time() >= time(6, 30):
        cutoff = time(6)
    earliest = datetime.combine(local.date(), cutoff, local.tzinfo)
    rows = []
    ids = set()
    for feature in data["features"]:
        geom = feature["geometry"]
        lon, lat = geom["coordinates"]
        if (feature["type"] != "Feature" or geom["type"] != "Point"
                or type(lon) not in (int, float) or type(lat) not in (int, float)
                or not (140 <= lon <= 160 and -38 <= lat <= -27)):
            raise ValueError("Expected a NSW WGS84 point")
        p = feature["properties"]
        key, name = p["id"], p["siteName"]
        forecast, result, rating = p["pollutionForecast"], p["latestResult"], p["latestResultRating"]
        if (not all(isinstance(s, str) and s.strip() for s in (key, name, forecast, result))
                or type(rating) is not int or key in ids):
            raise ValueError("Missing or duplicate site or invalid rating")
        if forecast not in ("Unlikely", "Possible", "Likely", "Forecast not available"):
            raise ValueError("Unrecognised pollution forecast")
        ids.add(key)
        observed = timestamp(p["latestResultObservationDate"])
        if observed > now:
            raise ValueError("Future sample observation")
        issued = None
        state = "unavailable"
        # Unavailable sites carry the request timestamp, not a forecast issue time.
        if forecast != "Forecast not available":
            issued = timestamp(p["pollutionForecastTimeStamp"])
            if issued > now:
                raise ValueError("Future forecast timestamp")
            state = "current" if issued >= earliest else "stale"
        rows.append(dict(site=name, id=key, longitude=lon, latitude=lat,
                         pollution_forecast=forecast if state == "current" else None,
                         forecast_state=state,
                         forecast_timestamp=p["pollutionForecastTimeStamp"] if issued else None,
                         sample_result=result, sample_rating=rating,
                         sample_observed=p["latestResultObservationDate"]))
    return rows


def lookup(args, meta):
    data = nzfetch.fetch_json(URL, timeout=10, max_bytes=1_000_000, allowed_hosts={"api.beachwatch.nsw.gov.au"})
    now = datetime.now(timezone.utc)
    meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
    rows = parse_feed(data, now)
    matches = []
    for row in rows:
        if args.site and args.site.strip().casefold() not in row["site"].casefold():
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        matches.append(row)
    meta.update(feed_count=len(rows), total_matches=len(matches), paging_complete=True,
                coverage="One Beachwatch feed. No independent site total.", scope=SCOPE)
    if not matches:
        raise InputError("No matching site in the Beachwatch feed. Conditions unknown.")
    matches.sort(key=lambda r: r["site"].casefold())
    shown = matches[:args.limit]
    current = [r["forecast_timestamp"] for r in shown if r["forecast_state"] == "current"]
    meta.update(returned=len(shown), truncated=len(matches) > len(shown),
                partial=len(current) < len(shown),
                latest_data=max(current or [r["sample_observed"] for r in shown], key=timestamp),
                latest_data_kind="forecast" if current else "sample")
    if meta["partial"]:
        meta["warning"] = "One or more forecasts are unavailable or stale. Do not substitute sample results."
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in shown], meta)
    return result_envelope(shown, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(x.startswith("--format=") for x in argv) or "--format" in argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="part of a swimming site name")
    parser.add_argument("--limit", type=int, default=20, help="maximum sites to return (default 20)")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.limit < 1 or (args.site is not None and not args.site.strip()):
            raise InputError("Use a positive limit and a non-blank site name")
        payload = lookup(args, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code = 6
        payload = error_envelope(code, f"Beachwatch request failed: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        payload = error_envelope(6, f"Invalid Beachwatch data: {exc}", meta)
    if machine:
        print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {LICENCE}\n{URL} · retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_matches']} matches in {meta['feed_count']} sites. {SCOPE}")
        for row in payload["results"]:
            print(f"{row['site']} · pollution {row['pollution_forecast'] or row['forecast_state']} "
                  f"{row['forecast_timestamp'] or ''} · sample {row['sample_result']} {row['sample_observed']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
