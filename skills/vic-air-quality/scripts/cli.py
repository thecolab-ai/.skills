#!/usr/bin/env python3
"""Read EPA Victoria air monitoring sites or regional forecasts."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.epa.vic.gov.au"
ROOT = f"https://{HOST}/api/environment/air/"
OWNER = "Environment Protection Authority Victoria"
LICENCE = "© Copyright State Government of Victoria, CC BY 4.0 with exclusions"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {key}")
    return value.strip()


def interval(row):
    times = []
    for key in ("since", "until"):
        raw = text(row, key)
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", raw):
            raise ValueError("Invalid UTC timestamp")
        times.append(datetime.fromisoformat(raw[:-1] + "+00:00"))
    start, end = times
    if start >= end:
        raise ValueError("Invalid interval")
    return start, end


def measurement(key, entries, end):
    if not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict):
        raise ValueError("Expected one current reading")
    item = entries[0]
    name, series = text(item, "paramName"), text(item, "timeSeries")
    if key != name + "|" + series or series not in ("1HR_AV", "8HR_AV", "24HR_AV"):
        raise ValueError("Changed parameter or averaging period")
    start, until = interval(item)
    hours = int(series.split("HR")[0])
    if until != end:
        raise ValueError("Reading outside site update")
    raw = item.get("averageValue")
    unit, value = None, None
    if raw is not None:
        if isinstance(raw, bool) or not math.isfinite(float(raw)):
            raise ValueError("Invalid value")
        if until - start != timedelta(hours=hours):
            raise ValueError("Inconsistent measurement times")
        value, unit = float(raw), unescape(text(item, "unit"))
    return dict(parameter=name, hours=hours, average=value, unit=unit,
                label=text(item, "healthAdvice"), since=item["since"], until=item["until"])


def parse_record(row, forecasts, now):
    start, end = interval(row)
    result = dict(since=row["since"], until=row["until"])
    if forecasts:
        if start > now or end - start > timedelta(hours=25):
            raise ValueError("Future or invalid forecast interval")
        result.update(region=text(row, "regionName"), forecast=text(row, "forecast"))
        issues = ["Forecast unavailable"] if result["forecast"] == "No data" else []
    else:
        if end - start != timedelta(hours=1) or end > now:
            raise ValueError("Future or invalid site interval")
        result.update(site=text(row, "siteName"), site_type=text(row, "siteType"),
                      id=text(row, "id"), region=text(row, "region"),
                      category=text(row, "healthAdvice"), measurements=[])
        issues = ["Site category unavailable"] if result["category"] == "No data" else []
        params = row.get("parameters")
        if not isinstance(params, dict) or not params:
            raise ValueError("Missing site parameters")
        for key, entries in params.items():
            try:
                reading = measurement(key, entries, end)
                result["measurements"].append(reading)
                if reading["average"] is None or reading["label"] == "No data":
                    issues.append(f"{key} missing value or label")
            except (TypeError, ValueError, OverflowError) as exc:
                issues.append(f"{key} skipped ({exc})")
        if not result["measurements"]:
            raise ValueError("No verifiable measurements")
    if forecasts and end <= now:
        issues.append("Expired forecast. Current forecast unknown.")
    if not forecasts and now - end > timedelta(hours=3):
        issues.append("Stale observations over three hours old. Current conditions unknown.")
    result["issues"] = issues
    return result


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["sites", "forecasts"])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--site", help="Site name fragment (sites only)")
    group.add_argument("--region", help="Region name fragment")
    parser.add_argument("--json", action="store_true")
    url = f"https://{HOST}/check-air-and-water-quality"
    try:
        args = parser.parse_args(argv)
        forecasts = args.command == "forecasts"
        term = args.site if args.site is not None else args.region
        if forecasts and args.site is not None:
            raise Invalid("Forecasts accept --region only")
        if term is not None and not plain(term):
            raise Invalid("Supply a nonblank name")
        url = ROOT + args.command
        # Forecasts include district boundary geometry, even for name-only lookups.
        limit = 3_000_000 if forecasts else 1_000_000
        data = nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=12, max_bytes=limit)
        if not isinstance(data, list) or not data:
            raise ValueError("Empty or changed EPA feed")
        now = now or datetime.now(timezone.utc)
        results, skipped = [], []
        for i, row in enumerate(data, 1):
            label = f"row {i}"
            try:
                if not isinstance(row, dict):
                    raise ValueError("Expected object")
                label += " " + str(row.get("regionName" if forecasts else "siteName", ""))
                record = parse_record(row, forecasts, now)
            except ValueError as exc:
                skipped.append(f"{label} ({exc})")
                continue
            if term is None or plain(term) in plain(record["site" if args.site else "region"]):
                results.append(record)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(timezone="UTC", total=len(data), returned=len(results), skipped=skipped,
                    skipped_count=len(skipped), paging_complete=True,
                    partial=bool(skipped or any(r["issues"] for r in results)))
        if not results:
            if skipped:
                return error_envelope(6, "No verified matches. Check skipped records.", meta)
            raise Invalid("No matching site or region in EPA feed")
        meta["latest_data"] = max(r["since" if forecasts else "until"] for r in results)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], LICENCE)
        print(f"{m['returned']}/{m['total']} records, UTC", "Partial" if m["partial"] else "")
        for issue in m["skipped"]:
            print("Skipped", issue)
        for row in data["results"]:
            print(row["region"], row["since"], "to", row["until"])
            if "forecast" in row:
                print(" Forecast", row["forecast"])
            else:
                print(" ", row["site"], row["site_type"], row["id"], row["category"])
                for reading in row["measurements"]:
                    value = "unknown" if reading["average"] is None else f"{reading['average']} {reading['unit']}"
                    print("   ", reading["parameter"], reading["hours"], "h ending", reading["until"],
                          value, reading["label"])
            for issue in row["issues"]:
                print("  Partial:", issue)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
