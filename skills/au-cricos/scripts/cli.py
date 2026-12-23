#!/usr/bin/env python3
"""Read one course and its locations from the dated Australian CRICOS export."""
import argparse
import csv
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

RESOURCE = "f0597b1f-459b-4aa9-8d08-591d3bc1eeae"
INFO = "https://data.gov.au/data/api/3/action/resource_show?id=" + RESOURCE
URL = ("https://data.gov.au/data/dataset/e5ae7059-bfa8-4fa4-a5c0-c13cf3520193/"
       f"resource/{RESOURCE}/download/cricos-providers-courses-locations.zip")
OWNER = "Australian Government Department of Education"
LICENCE = "CC BY 2.5 Australia"
NETWORK = {"timeout": 15, "allowed_hosts": {"data.gov.au"}}
KEYS = ["CRICOS Provider Code", "Institution Name", "CRICOS Course Code"]
COSTS = ["Tuition Fee", "Non Tuition Fee", "Estimated Total Course Cost"]
COURSE = ["Course Name", "Course Level", "Course Language", "Duration (Weeks)", *COSTS, "Expired"]
LOCATION = ["Location Name", "Location City", "Location State"]
CODE = r"[0-9]{6}[0-9A-Z]"
NOTE = ("Monthly snapshot. Expired is the source flag at that date. Check the live CRICOS "
        "register for current details. Fees are course amounts in AUD, not annual quotes.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def snapshot(response, today):
    item = response["result"]
    if (response["success"] is not True or item["id"] != RESOURCE or item["state"] != "active"
            or item["format"] != "ZIP" or item["url"] != URL):
        raise ValueError("unexpected CRICOS resource")
    label, = re.findall(r"snapshot of the CRICOS as at (\d{1,2} [A-Za-z]+ \d{4})", item["description"])
    stamp = datetime.strptime(label, "%d %B %Y").date()
    if not 0 <= (today - stamp).days <= 50:
        raise ValueError(f"stale or future CRICOS export {stamp}")
    return stamp.isoformat(), item["size"]


def matching(archive, name, columns, code):
    with archive.open(f"CRICOS {name}.csv") as src:
        reader = csv.DictReader(io.TextIOWrapper(src, encoding="utf-8-sig", newline=""), strict=True)
        headers = reader.fieldnames or []
        if len(set(headers)) != len(headers) or not set(KEYS + columns) <= set(headers):
            raise ValueError(f"changed {name} headings")
        found = []
        count = 0
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"malformed {name} row")
            if not any(row.values()):  # trailing delimiter-only rows in the course export
                continue
            if (not re.fullmatch(CODE, row[KEYS[2]]) or not re.fullmatch(r"[0-9]{5}[A-Z0-9]", row[KEYS[0]])
                    or not row[KEYS[1]].strip()):
                raise ValueError(f"invalid {name} identifiers")
            count += 1
            if row[KEYS[2]] == code:
                found.append({k: row[k].strip() or None for k in KEYS + columns})
        if not count:
            raise ValueError(f"empty {name} export")
        return found


def parse(body, code):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if (len(archive.namelist()) != len(set(archive.namelist())) or
                sum(entry.file_size for entry in archive.infolist()) > 32_000_000):
            raise ValueError("oversized or duplicate export members")
        courses = matching(archive, "Courses", COURSE, code)
        locations = matching(archive, "Course Locations", LOCATION, code)
    if not courses and not locations:
        raise InvalidInput(f"No match for {code} in this CRICOS snapshot. Registration unknown.")
    if len(courses) != 1:
        raise ValueError("missing or duplicate course record")
    course = courses[0]
    if (not all(course[k] for k in COURSE[:3]) or course["Expired"] not in ("Yes", "No")
            or not re.fullmatch("[0-9]+", course["Duration (Weeks)"] or "")):
        raise ValueError("missing course details or invalid expiry or duration")
    for field in COSTS:
        amount = course[field]
        if amount is not None and not re.fullmatch(r"\$[0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2}", amount):
            raise ValueError(f"unexpected {field}")
    for loc in locations:
        if any(loc[k] != course[k] for k in KEYS) or not loc["Location Name"]:
            raise ValueError("inconsistent course location")
    course["locations"] = [{k: loc[k] for k in LOCATION} for loc in locations] or None
    return course


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="seven-character CRICOS course code including leading zeros")
    parser.add_argument("--json", action="store_true")
    meta = provenance(INFO, OWNER, licence=LICENCE)
    try:
        code = parser.parse_args(argv).code.strip().upper()
        if not re.fullmatch(CODE, code):
            raise InvalidInput("expected six digits followed by a digit or letter")
        response = nzfetch.fetch_json(INFO, max_bytes=200_000, **NETWORK)
        stamp, size = snapshot(response, datetime.now(ZoneInfo("Australia/Sydney")).date())
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        body, _, final = nzfetch.fetch_bytes(URL, max_bytes=5_000_000, **NETWORK)
        if final != URL or len(body) != size:
            raise ValueError("CRICOS download URL or size differs from catalogue")
        course = parse(body, code)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify CRICOS export: {exc}", meta)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(total=1, location_rows=len(course["locations"] or []), paging_complete=True,
                catalogue_url=INFO, currency="AUD", note=NOTE)
    return result_envelope([course], meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print(f"CRICOS · {meta['latest_data']} · one course · {meta['location_rows']} location rows")
        print(NOTE)
        for key in KEYS + COURSE:
            print(f"{key}: {row[key] or 'unknown'}")
        if not row["locations"]:
            print("Locations unknown")
        for location in row["locations"] or []:
            print(" · ".join(location[key] or "unknown" for key in LOCATION))
        print(f"{OWNER} · {LICENCE} · retrieved {meta['retrieved_at']}\n{URL}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
