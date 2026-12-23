#!/usr/bin/env python3
"""Read one year of Snowy Hydro snow depth measurements for personal use."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.snowyhydro.com.au/wp-content/themes/snowyhydro/inc/getData.php"
COURSES = ("Deep Creek", "Spencers Creek", "Three Mile Dam")
COPYRIGHT = "© Snowy Hydro Limited. All rights reserved. Personal use on one computer only."
NOTICE = ("Dated measurements only. Updates are irregular and missing dates are unknown. "
          "No current conditions implied. Timestamps have no published UTC offset.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def parse_year(data, year, today):
    if not isinstance(data, dict) or set(data) != {str(year)}:
        raise ValueError("Missing or unexpected year")
    series = data[str(year)]["snowyhydro"]
    if set(series) != {"level"} or not isinstance(series["level"], list):
        raise ValueError("Unexpected season fields or pagination")
    seen, rows = set(), []
    for day in series["level"]:
        date = datetime.strptime(day["-date"], "%Y-%m-%d").date()
        if date.year != year or date > today:
            raise ValueError("Measurement outside requested year or in future")
        if "snow" not in day:
            if "lake" not in day or set(day) != {"-date", "lake"}:
                raise ValueError("Unexpected daily record")
            continue
        samples = day["snow"]
        if isinstance(samples, dict):
            samples = [samples]
        if not isinstance(samples, list) or not samples:
            raise ValueError("Unexpected snow data")
        for sample in samples:
            course = sample["-name"]
            stamp = datetime.strptime(sample["-dataTimestamp"], "%Y-%m-%dT%H:%M:%S")
            if course not in COURSES or stamp.date() != date or (course, date) in seen:
                raise ValueError("Unknown course, inconsistent date or duplicate measurement")
            seen.add((course, date))
            value, flag = sample["#text"], sample["-quality"]
            if not isinstance(flag, str) or flag.strip() != "G":
                raise ValueError(f"Unrecognised quality at {course} on {date}")
            if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?", value):
                raise ValueError(f"Invalid depth at {course} on {date}")
            rows.append(dict(course=course, date=date.isoformat(), depth_cm=float(value),
                             quality=flag.strip(), source_timestamp=sample["-dataTimestamp"]))
    if not rows:
        raise ValueError(f"No snow depth measurements found in {year}")
    return sorted(rows, key=lambda row: (row["date"], row["course"]))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, required=True, help="calendar year from 1954")
    parser.add_argument("--course", help="exact course name ignoring case")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "Snowy Hydro Limited", licence=COPYRIGHT)
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        if not 1954 <= args.year <= today.year:
            raise InvalidInput(f"Year must be from 1954 to {today.year}")
        chosen = None
        if args.course is not None:
            chosen = next((c for c in COURSES if c.casefold() == args.course.strip().casefold()), None)
            if chosen is None:
                raise InvalidInput("Choose a course from " + ", ".join(COURSES))
        url = f"{URL}?yearA={args.year}&yearB={args.year}"
        meta["source_url"] = url
        data = nzfetch.fetch_json(url, allowed_hosts={"www.snowyhydro.com.au"}, timeout=18, max_bytes=500000)
        meta["retrieved_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = parse_year(data, args.year, today)
        total = len(rows)
        absent = sorted(set(COURSES) - {r["course"] for r in rows})
        if chosen:
            rows = [r for r in rows if r["course"] == chosen]
            if not rows:
                raise ValueError(f"No measurements found for {chosen} in {args.year}")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Unavailable Snowy Hydro report: {exc}", meta)
    meta.update(latest_data=rows[-1]["date"], year=args.year, year_observations=total, returned=len(rows),
                courses_without_reports=absent, paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{COPYRIGHT}\n{meta['source_url']} • retrieved {meta['retrieved_at']}\n{NOTICE}")
        print(f"{meta['returned']} of {meta['year_observations']} measurements for {meta['year']}")
        if meta["courses_without_reports"]:
            print("No reports for", ", ".join(meta["courses_without_reports"]))
        print("Date | Snow course | Depth (cm) | Quality")
        for r in result["results"]:
            print(r["date"], r["course"], r["depth_cm"], r["quality"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
