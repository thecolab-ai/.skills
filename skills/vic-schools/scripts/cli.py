#!/usr/bin/env python3
"""Find Victorian schools in the latest annual DataVic locations directory."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

CATALOG = "https://discover.data.vic.gov.au/api/3/action/package_search?q=title%3A%22School+Locations%22&rows=100"
ZONE = "Australia/Melbourne"
SECTORS = ("Government", "Catholic", "Independent")
TYPES = ("Primary", "Secondary", "Pri/Sec", "Special", "Language")
FIELDS = ("Education_Sector", "School_No", "School_Name", "School_Type", "School_Status",
          "Address_Line_1", "Address_Line_2", "Address_Town", "Address_State", "Address_Postcode",
          "Full_Phone_No", "Region", "Area", "LGA_Name", "X", "Y")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normal(value):
    return " ".join(value.replace("’", "'").casefold().split())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    for field in ("name", "suburb", "postcode", "council"):
        parser.add_argument("--" + field, type=normal)
    parser.add_argument("--sector", type=normal, choices=list(map(normal, SECTORS)))
    parser.add_argument("--type", type=normal, choices=list(map(normal, TYPES)))
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 200:
        raise InputError("Supply a limit from 1 to 200")
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("Supply a four digit postcode")
    if "" in vars(args).values() or not any((args.name, args.suburb, args.postcode, args.council,
                                            args.type, args.sector, args.bbox)):
        raise InputError("Supply at least one filter and leave no filter blank")
    return args


def release(data, today, meta):
    result = data["result"]
    records = result["results"]
    if data["success"] is not True or not isinstance(records, list) or result["count"] != len(records):
        raise ValueError("Incomplete catalogue results")
    years = {}
    for item in records:
        match = re.fullmatch(r"school-locations-([0-9]{4})", item["name"])
        if match:
            year = int(match[1])
            if year in years:
                raise ValueError("Duplicate directory edition")
            years[year] = item
    if not years:
        raise ValueError("No annual directory in catalogue")
    year = max(years)
    dataset = years[year]
    if (dataset["organization"]["name"] != "performance-and-evaluation-division"
            or dataset["license_title"] != "Creative Commons Attribution 4.0 International"):
        raise ValueError("Publisher or licence changed")
    resource, = [r for r in dataset["resources"] if r["format"] == "CSV"]
    issued = date.fromisoformat(resource["release_date"])
    url = resource["url"]
    target = urlsplit(url)
    size = resource["filesize"]
    if (target.scheme != "https" or target.netloc != "content.vic.gov.au"
            or type(size) is not int or not 1 <= size <= 3_000_000 or issued > today or year > today.year
            or resource["period_start"] != f"{year}-01-01" or resource["period_end"] != f"{year}-12-31"):
        raise ValueError("Unexpected file, release date or coverage period")
    meta.update(source_url=url, latest_data=issued.isoformat(), edition=year, time_zone=ZONE,
                dataset_url="https://discover.data.vic.gov.au/dataset/" + dataset["name"],
                historical=year < today.year,
                note="Annual register snapshot. Status codes are as published. Current operation and enrolment unknown.")
    return size


def schools(blob):
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = blob.decode("cp1252")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    names = reader.fieldnames or []
    if not set(FIELDS) <= set(names) or len(set(names)) != len(names):
        raise ValueError("Missing or repeated directory columns")
    for record in reader:
        if None in record or None in record.values():
            raise ValueError("Incomplete school row")
        row = {k: record[k].strip() for k in FIELDS}
        if (any(not row[k] for k in FIELDS if k not in ("Address_Line_2", "Full_Phone_No"))
                or row["Education_Sector"] not in SECTORS or row["School_Type"] not in TYPES
                or row["Address_State"] != "VIC" or not re.fullmatch("[0-9]{4}", row["Address_Postcode"])):
            raise ValueError("Unexpected school record")
        row["X"], row["Y"] = float(row["X"]), float(row["Y"])
        if not (140 < row["X"] < 151 and -40 < row["Y"] < -33):
            raise ValueError("Invalid school coordinates")
        yield row


def matches(row, args):
    for key, value in (("School_Name", args.name), ("LGA_Name", args.council)):
        if value and value not in normal(row[key]):
            return False
    for key, value in (("Address_Town", args.suburb), ("Address_Postcode", args.postcode),
                       ("Education_Sector", args.sector), ("School_Type", args.type)):
        if value and value != normal(row[key]):
            return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["X"] <= east and south <= row["Y"] <= north
    return True


def read(argv, today=None):
    meta = provenance(CATALOG, "Victorian Department of Education", licence="CC BY 4.0")
    try:
        args = arguments(argv)
        today = today or datetime.now(ZoneInfo(ZONE)).date()
        catalog = nzfetch.fetch_json(CATALOG, timeout=20, max_bytes=1_000_000,
                                     allowed_hosts={"discover.data.vic.gov.au"})
        size = release(catalog, today, meta)
        blob, _, _ = nzfetch.fetch_bytes(meta["source_url"], timeout=20, max_bytes=3_000_000,
                                         allowed_hosts={"content.vic.gov.au"})
        if len(blob) != size:
            raise ValueError("Download size differs from catalogue")
        rows = list(schools(blob))
        if not rows:
            raise ValueError("Empty directory")
        found = [r for r in rows if matches(r, args)]
        selected = found[:args.limit]
        meta.update(directory_rows=len(rows), matched=len(found), returned=len(selected),
                    paging_complete=True, truncated=len(found) > args.limit)
        if not found:
            raise InputError(f"No matching records in the {meta['edition']} directory. Check all filters.")
        if args.format == "geojson":
            return geojson_envelope([{"type": "Feature", "properties": r,
                                      "geometry": {"type": "Point", "coordinates": [r["X"], r["Y"]]}}
                                     for r in selected], meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, csv.Error, AttributeError) as exc:
        return error_envelope(6, f"Invalid school directory: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['publisher']} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['edition']} | released {meta['latest_data']} | {ZONE}", "(historical)" if meta["historical"] else "")
        print(f"{meta['returned']} of {meta['matched']} matches | {meta['note']}")
        for row in data["results"]:
            print(f"{row['School_Name']} | {row['Education_Sector']} | {row['School_Type']} | code {row['School_Status']}")
            address = " ".join(row[k] for k in FIELDS[5:10] if row[k])
            print(f"{address} | {row['Full_Phone_No'] or 'phone unknown'} | {row['LGA_Name']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
