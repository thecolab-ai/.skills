#!/usr/bin/env python3
"""Read daily precipitation and temperature at one Australian GHCN-Daily station."""
import argparse
from calendar import monthrange
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.ncei.noaa.gov/access/services/data/v1"
FIELDS = {"PRCP": "precipitation_mm", "TMIN": "minimum_c", "TMAX": "maximum_c"}
NOTICE = ("GHCN-Daily v3, doi:10.7289/V5D21VHZ. Dates as reported, observation boundaries unknown. "
          "Incomplete months and reporting delays are possible. Missing and withheld values are unknown.")
EAST = timezone(timedelta(hours=11))


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def same_request(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == "https" and actual.netloc.lower() in {requested.netloc, requested.netloc + ":443"}
            and actual.path.rstrip("/") == requested.path.rstrip("/")
            and sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            == sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict")))


def fetch_json(url, **opts):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **opts)
    if not same_request(url, final):
        raise ValueError("Redirect changed the requested endpoint or search")
    return json.loads(body.decode("utf-8"))


def number(value):
    # float() alone accepts Python digit separators such as "1_2".
    if isinstance(value, bool) or (isinstance(value, str) and "_" in value):
        raise ValueError("Invalid number")
    return float(value)


def measurement(record, key):
    attr = key + "_ATTRIBUTES"
    if key not in record and attr not in record:
        return dict(value=None, reason="missing")
    flags = record[attr]
    if not re.fullmatch(r"[A-Za-z]?,[A-Za-z0-9]?,[A-Za-z0-9](?:,[0-9]{0,4})?", flags):
        raise ValueError(f"Unexpected {key} attributes")
    measure, quality, _ = flags.split(",")[:3]
    value = number(record[key])
    reason = None
    if quality:
        reason = "quality flag"
    elif key == "PRCP" and measure == "T":
        reason = "trace"
    elif key == "PRCP" and measure in ("A", "C", "E"):
        reason = "partial day precipitation"
    elif key == "PRCP" and measure in ("H", "I", "P"):
        reason = "uncertain precipitation"
    elif measure and measure not in ("ABCDEFG" if key == "PRCP" else "H"):
        reason = "unsupported measurement flag"
    elif not (0 <= value <= 3000 if key == "PRCP" else -100 <= value <= 80):
        raise ValueError(f"Invalid {key} value")
    return dict(value=None if reason else value, reason=reason, attributes=flags)


def station_location(item):
    values = [item.get(key) for key in ("LATITUDE", "LONGITUDE", "ELEVATION")]
    try:
        lat, lon, elevation = map(number, values)
    except (ValueError, TypeError, OverflowError):
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180 and -500 < elevation < 9000:
        return (lat, lon, elevation)
    return None


def parse(data, station, days, today):
    if data == []:
        return None, [], [], [], None
    if not isinstance(data, list):
        raise ValueError("No matching station data or changed response")
    reports = {}
    names = set()
    locations = set()
    skipped = []
    rejected = set()
    counts = Counter(item["DATE"] for item in data if isinstance(item, dict)
                     and item.get("STATION") == station and item.get("DATE") in days)
    for position, item in enumerate(data, 1):
        stamp = item.get("DATE") if isinstance(item, dict) else None
        label = f"row {position}"
        if isinstance(stamp, str):
            label += f" ({stamp})"
        try:
            if not isinstance(item, dict) or item.get("STATION") != station:
                raise ValueError("station mismatch")
            if stamp not in days or stamp > today:
                raise ValueError("unexpected date")
            if counts[stamp] > 1:
                raise ValueError("duplicate date")
            name = item.get("NAME")
            if (not isinstance(name, str) or not name.endswith(", AS")
                    or not name[:-4].strip() or "\ufffd" in name):
                raise ValueError("invalid station name")
            if not any(k in item for k in FIELDS):
                raise ValueError("no requested fields")
            reports[stamp] = {field: measurement(item, k) for k, field in FIELDS.items()}
            names.add(name)
            if location := station_location(item):
                locations.add(location)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            skipped.append(f"{label} {exc}")
            if stamp in days:
                rejected.add(stamp)
    if not reports:
        raise ValueError("No verifiable reports in populated series")
    if len(names) != 1:
        raise ValueError("Station name changed within the month")
    rows = []
    for day in days:
        if day > today:
            break
        reason = "skipped report" if day in rejected else "no report"
        values = reports.get(day) or {k: dict(value=None, reason=reason) for k in FIELDS.values()}
        rows.append(dict(date=day, **values))
    location = locations.pop() if len(locations) == 1 else None
    return names.pop(), rows, sorted(reports), skipped, location


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", required=True, help="six digits including leading zeroes, optionally prefixed by ASN00")
    parser.add_argument("--month", required=True, help="YYYY-MM")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "NOAA National Centers for Environmental Information")
    try:
        args = parser.parse_args(argv)
        args.station = args.station.strip().upper().removeprefix("ASN00")
        if not re.fullmatch("[0-9]{6}", args.station):
            raise InvalidInput("Give the six-digit Australian station number, e.g. 066037")
        station = "ASN00" + args.station
        args.month = re.sub("[\u2010-\u2015\u2212]", "-", args.month.strip())
        try:
            first = date.fromisoformat(args.month + "-01")
        except ValueError:
            raise InvalidInput("Use YYYY-MM") from None
        if first.isoformat()[:7] != args.month or first > datetime.now(EAST).date() or first.year < 1700:
            raise InvalidInput("Use a historical calendar month in YYYY-MM format")
        days = [(first + timedelta(days=i)).isoformat() for i in range(monthrange(first.year, first.month)[1])]
        url = URL + "?" + urlencode(dict(dataset="daily-summaries", stations=station, startDate=days[0],
                                         endDate=days[-1], dataTypes=",".join(FIELDS), units="metric",
                                         includeAttributes="true", includeStationName="true",
                                         includeStationLocation="true", format="json"), safe=",")
        meta["source_url"] = url
        data = fetch_json(url, allowed_hosts={"www.ncei.noaa.gov"}, timeout=20, max_bytes=100000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        name, rows, dates, skipped, location = parse(data, station, days, now.astimezone(EAST).date().isoformat())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid or unavailable GHCN-Daily series: {exc}", meta)
    meta.update(latest_data=dates[-1] if dates else None, station=station, name=name, month=args.month, days_in_month=len(days),
                reporting_days=len(dates), returned=len(rows), paging_complete=True, notice=NOTICE if rows else "No reports listed. Station coverage and weather unknown. " + NOTICE,
                days_with_value={k: sum(r[k]["value"] is not None for r in rows) for k in FIELDS.values()})
    meta.update(skipped_count=len(skipped), skipped=skipped)
    if skipped:
        meta["notice"] += f" Skipped {len(skipped)} report(s) " + ", ".join(skipped)
    if location:
        lat, lon, elevation = location
        meta["station_location"] = dict(latitude=lat, longitude=lon, elevation_m=elevation)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"NOAA NCEI • {meta['source_url']} • retrieved {meta['retrieved_at']}\n{meta['notice']}")
        print(f"{meta['station']} {meta['name']} • reports for {meta['reporting_days']} of "
              f"{meta['days_in_month']} days • latest {meta['latest_data']}")
        if location := meta.get("station_location"):
            print(f"Station latitude {location['latitude']}, longitude {location['longitude']}, "
                  f"elevation {location['elevation_m']} m")
        print("Date | Precipitation mm | Min °C | Max °C")
        for r in result["results"]:
            print(r["date"], *(r[k]["reason"] or r[k]["value"] for k in FIELDS.values()), sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
