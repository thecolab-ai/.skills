#!/usr/bin/env python3
"""Look up services in the Ministry's nightly ECE directory."""
import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "catalogue.data.govt.nz"
RESOURCE = "a9d65b07-8483-4b05-bdfd-d2abe4f38827"
SOURCE = f"https://{HOST}/api/3/action/resource_show?id={RESOURCE}"
PREFIX = f"https://{HOST}/dataset/c1923d33-e781-46c9-9ea1-d9b850082be4/resource/{RESOURCE}/download/"
FIELDS = {
    "ECE_Id": "id", "Org_Name": "name", "Add1_Line1": "street", "Add1_Suburb": "suburb",
    "Add1_City": "city", "Org_Type": "type", "Authority": "ownership",
    "20_Hrs_ECE": "twenty_hours_ece", "All_Children": "licensed_places",
    "Under_2s": "licensed_under_twos",
}
CAVEAT = ("Licensed maximums in children, not vacancies. 20 Hours ECE indicates funding. "
          "Homebased Network addresses are for coordinators.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--id", help="exact Ministry service number")
    parser.add_argument("--name", help="part of the service name")
    parser.add_argument("--city", help="exact town or city")
    parser.add_argument("--suburb", help="exact suburb")
    parser.add_argument("--type", help="exact directory type such as Free Kindergarten")
    parser.add_argument("--twenty-hours", choices=("yes", "no"), dest="twenty_hours_ece")
    parser.add_argument("--limit", type=int, default=20, help="1–100 results")
    parser.add_argument("--offset", type=int, default=0, help="skip this many matches")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        parser.error("Use --limit 1–100 and a non-negative --offset")
    if args.id is not None and not re.fullmatch("[0-9]+", args.id):
        parser.error("Expected a numeric service number")
    if any(isinstance(v, str) and not fold(v) for v in vars(args).values()):
        parser.error("Empty search value")
    if not any((args.id, args.name, args.city, args.suburb, args.type, args.twenty_hours_ece)):
        parser.error("Supply a service, location, type or funding filter")
    return args


def fold(value):
    return unicodedata.normalize("NFD", value or "").replace("\u0304", "").casefold().strip()


def parse_csv(body):
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), escapechar="\\", strict=True)
    header = next(reader, [])
    if not FIELDS.keys() <= set(header) or len(header) != len(set(header)):
        raise ValueError("Missing or repeated directory columns")
    rows = []
    ids = set()
    for values in reader:
        if len(values) != len(header):
            raise ValueError("Incomplete directory row")
        raw = dict(zip(header, values))
        row = {key: raw[field].strip() or None for field, key in FIELDS.items()}
        if not (row["id"] or "").isdigit() or row["id"] in ids or not row["name"] or not row["type"]:
            raise ValueError("Missing service information or duplicate service number")
        ids.add(row["id"])
        for key in ("licensed_places", "licensed_under_twos"):
            if row[key] is not None:
                if not re.fullmatch("[0-9]+", row[key]):
                    raise ValueError("Invalid licensed capacity")
                row[key] = int(row[key])
        if row["twenty_hours_ece"] not in ("Yes", "No", "Unknown", None):
            raise ValueError("Unrecognised 20 Hours ECE value")
        rows.append(row)
    if not rows:
        raise ValueError("Empty ECE directory")
    return rows


def directory(meta):
    data = nzfetch.fetch_json(SOURCE, allowed_hosts={HOST}, timeout=10)
    if not isinstance(data, dict) or data.get("success") is not True:
        raise ValueError("Invalid catalogue response")
    info = data.get("result")
    if not isinstance(info, dict) or info.get("id") != RESOURCE:
        raise ValueError("Unexpected directory resource")
    url = info.get("url")
    if not isinstance(url, str) or not re.fullmatch(
            re.escape(PREFIX) + r"ecedirectory-\d{2}-\d{2}-\d{4}-\d{6}\.csv", url):
        raise ValueError("Unexpected directory download link")
    stamp = datetime.strptime(url[len(PREFIX):], "ecedirectory-%d-%m-%Y-%H%M%S.csv")
    meta.update(source_url=url, latest_data=stamp.isoformat(), timezone="Pacific/Auckland")
    age = (datetime.now(NZ).date() - stamp.date()).days
    if not 0 <= age <= 2:
        raise ValueError("Nightly directory date is stale or in the future")
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=8_000_000)
    if final != url or not body or len(body) != info.get("size"):
        raise ValueError("Unexpected or incomplete ECE directory download")
    return parse_csv(body)


def search(args, rows, meta):
    for key in ("id", "city", "suburb", "type", "twenty_hours_ece", "name"):
        value = getattr(args, key)
        if value is not None:
            query = fold(value)
            if key == "name":
                rows = [r for r in rows if query in fold(r[key])]
            else:
                rows = [r for r in rows if query == fold(r[key])]
            if not rows:
                raise InvalidInput(f"No directory matches for {key} with the supplied filters")
    if args.offset >= len(rows):
        raise InvalidInput("Offset exceeds available matches")
    rows.sort(key=lambda r: (fold(r["name"]), r["id"]))
    end = args.offset + args.limit
    page = rows[args.offset:end]
    meta.update(total=len(rows), returned=len(page), offset=args.offset, complete=end >= len(rows),
                next_offset=end if end < len(rows) else None, note=CAVEAT)
    return result_envelope(page, meta)


def run(argv):
    meta = provenance(SOURCE, "Ministry of Education", licence="CC BY 4.0")
    try:
        args = arguments(argv)
        rows = directory(meta)
        meta["directory_total"] = len(rows)
        return search(args, rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, ValueError, csv.Error) as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['latest_data']} NZ • retrieved {m['retrieved_at']} • {m['licence']}")
        print(m["source_url"])
        print(f"{m['returned']} of {m['total']} matches from offset {m['offset']}. {m['note']}")
        for r in result["results"]:
            address = ", ".join(filter(None, (r["street"], r["suburb"], r["city"])))
            print(f"{r['id']}  {r['name']} • {r['type']} • {r['ownership'] or 'unknown ownership'}")
            print(f"  {address or 'unknown address'} • 20 Hours ECE: {r['twenty_hours_ece'] or 'unknown'}")
            counts = [r[k] if r[k] is not None else "unknown" for k in ("licensed_places", "licensed_under_twos")]
            print(f"  Licensed places: {counts[0]} • under two: {counts[1]}")
        print("Last page" if m["complete"] else f"Next page: --offset {m['next_offset']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
