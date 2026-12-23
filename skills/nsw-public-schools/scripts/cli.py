#!/usr/bin/env python3
"""Find NSW public schools by name, suburb or postcode."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

PACKAGE = "78c10ea3-8d04-4c9c-b255-bbf8547e37e7"
RESOURCE = "3e6d5f6a-055c-440d-a690-fc0537c31095"
CATALOGUE = "https://data.nsw.gov.au/data/api/3/action/package_show?id=" + PACKAGE
URL = f"https://data.nsw.gov.au/data/dataset/{PACKAGE}/resource/{RESOURCE}/download/master_dataset.csv"
OWNER = "NSW Department of Education"
LICENCE = "CC BY 4.0 (NSW Department of Education fields)"
FIELDS = ("School_code", "School_name", "Street", "Town_suburb", "Postcode", "Phone",
          "Website", "Level_of_schooling", "Selective_school", "Opportunity_class", "School_gender")
NETWORK = {"timeout": 12, "allowed_hosts": {"data.nsw.gov.au"}}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="part of a school name (3 or more characters)")
    group.add_argument("--suburb", help="exact town or suburb")
    group.add_argument("--postcode", help="four digits")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.postcode is not None:
        if not re.fullmatch("[0-9]{4}", args.postcode):
            raise InvalidInput("supply a four-digit postcode")
        return "Postcode", args.postcode
    if args.name is not None:
        if len(args.name.strip()) < 3:
            raise InvalidInput("supply at least three characters of a school name")
        return "School_name", args.name.strip().casefold()
    if not args.suburb.strip():
        raise InvalidInput("supply a suburb or town")
    return "Town_suburb", args.suburb.strip().casefold()


def download():
    response = nzfetch.fetch_json(CATALOGUE, max_bytes=500_000, **NETWORK)
    package = response["result"]
    if response["success"] is not True or package["id"] != PACKAGE:
        raise ValueError("unexpected Data.NSW package")
    resource, = (r for r in package["resources"] if r["id"] == RESOURCE)
    if resource["url"] != URL or resource["format"] != "CSV" or resource["state"] != "active":
        raise ValueError("expected an active master CSV")
    body, _, _ = nzfetch.fetch_bytes(URL, max_bytes=4_000_000, **NETWORK)
    if len(body) != resource["size"]:
        raise ValueError("CSV size differs from catalogue, possibly incomplete or refreshing")
    return body.decode("utf-8-sig")


def parse(text, field, value, today):
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    headers = reader.fieldnames or []
    if len(headers) != len(set(headers)) or not set((*FIELDS, "Date_extracted")) <= set(headers):
        raise ValueError("unexpected directory headings")
    codes, dates, matches = set(), set(), []
    for raw in reader:
        if None in raw or None in raw.values():
            raise ValueError("wrong number of CSV columns")
        row = {k: raw[k].strip() for k in FIELDS}
        code = row["School_code"]
        if (code in codes or not re.fullmatch("[0-9]{4}", code)
                or not re.fullmatch("[0-9]{4}", row["Postcode"])
                or not all(row.values()) or row["Opportunity_class"] not in ("Y", "N")
                or not re.fullmatch(r"https?://\S+", row["Website"])):
            raise ValueError(f"incomplete or duplicate directory record at line {reader.line_num}")
        codes.add(code)
        dates.add(raw["Date_extracted"])
        actual = row[field].casefold()
        if actual == value or (field == "School_name" and value in actual):
            matches.append(row)
    if len(dates) != 1:
        raise ValueError("empty directory or inconsistent extraction dates")
    stamp = dates.pop()
    if not 0 <= (today - date.fromisoformat(stamp)).days <= 180:
        raise ValueError(f"stale or future directory extract {stamp}")
    if not matches:
        raise InvalidInput(f"No match in the {stamp} NSW government school directory")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(total=len(matches), directory_records=len(codes), complete=True, catalogue_url=CATALOGUE)
    return result_envelope(matches, meta)


def lookup(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        field, value = query(argv)
        return parse(download(), field, value, datetime.now(ZoneInfo("Australia/Sydney")).date())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (KeyError, ValueError, TypeError, csv.Error) as exc:
        return error_envelope(6, f"Invalid NSW school directory: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} · {meta['latest_data']} · all {meta['total']} matches in {meta['directory_records']} records")
        for r in data["results"]:
            print(f"\n{r['School_name']} ({r['School_code']}) · {r['Level_of_schooling']} · {r['School_gender']}")
            print(f"  {r['Street']}, {r['Town_suburb']} {r['Postcode']} · {r['Phone']}")
            print(f"  {r['Selective_school']} · Opportunity class {r['Opportunity_class']} · {r['Website']}")
        print(f"\n{URL}\n{LICENCE} · retrieved {meta['retrieved_at']}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
