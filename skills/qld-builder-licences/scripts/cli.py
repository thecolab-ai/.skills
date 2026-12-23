#!/usr/bin/env python3
"""Find QBCC builder and trade licence classes in the daily Queensland register."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Queensland Building and Construction Commission"
HOST = "www.data.qld.gov.au"
API = "https://" + HOST + "/api/3/action/"
SOURCE = API + "package_show?id=qbcc-licensed-contractors-register"
RESOURCE = "25608781-b28c-44f8-8545-0ab18d84082f"
COLUMNS = ["_id", "Licence Number", "Licensee Name", "Licence Type DESC", "Financial Category DESC",
           "Financial Category CODE", "Licence Grade", "Licence Class Type"]
WARNING = ("The QBCC register includes both active and suspended licences. Current status unknown. "
           "Check QBCC's licence search for current details.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--number", help="QBCC licence number")
    group.add_argument("--name", help="full-text keywords in licensee name")
    parser.add_argument("--limit", type=int, default=10, help="1–50 rows")
    parser.add_argument("--offset", type=int, default=0, help="skip this many matches")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 50 or not 0 <= args.offset < 1_000_000:
        raise InvalidInput("Require limit 1–50 and offset 0–999999")
    if args.number is not None:
        if not re.fullmatch("[0-9]{1,10}", args.number) or not int(args.number):
            raise InvalidInput("Use a nonzero QBCC licence number of up to ten digits")
        return args, "filters", {"Licence Number": int(args.number)}
    name = args.name.strip()
    if not name.isprintable() or not any(c.isalnum() for c in name) or len(name) > 160:
        raise InvalidInput("Supply licensee name keywords (up to 160 printable characters)")
    return args, "q", {"Licensee Name": name}


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    if data["success"] is not True or not isinstance(data["result"], dict):
        raise ValueError("CKAN action unsuccessful")
    return data["result"]


def snapshot(today):
    package = fetch(SOURCE)
    resource, = (r for r in package["resources"] if r["id"] == RESOURCE)
    if (package["id"] != "980b6499-c0b4-491b-ba9c-1c7506368a50" or resource["format"] != "CSV"
            or package["update_frequency"] != "daily" or resource["datastore_active"] is not True
            or resource["datastore_contains_all_records_of_source_file"] is not True):
        raise ValueError("daily searchable register missing or incomplete")
    stamp = datetime.fromisoformat(resource["last_modified"])
    if not -1 <= (today - stamp.date()).days <= 2:
        raise ValueError("daily register is stale or future-dated")
    if not package["license_title"] or not package["license_url"]:
        raise ValueError("missing data licence")
    return stamp.isoformat(timespec="minutes"), package["license_title"], package["license_url"]


def licence_row(row, number):
    value = row["Licence Number"]
    if type(value) is not int or value <= 0 or (number and int(number) != value):
        raise ValueError("unexpected QBCC licence number")
    for key in COLUMNS[2:]:
        field = row[key]
        if field is None and key.startswith("Financial Category"):
            continue
        if not isinstance(field, str) or not field.strip() or "\ufffd" in field:
            raise ValueError(f"invalid or missing {key}")
    return dict(licence_number=value, licensee=row["Licensee Name"], licensee_type=row["Licence Type DESC"],
                grade=row["Licence Grade"], licence_class=row["Licence Class Type"],
                financial_category=row["Financial Category DESC"], financial_code=row["Financial Category CODE"],
                licence_status=None)


def lookup(query_parts, today):
    args, key, selection = query_parts
    stamp, licence, licence_url = snapshot(today)
    params = dict(resource_id=RESOURCE, fields=",".join(COLUMNS), limit=args.limit,
                  offset=args.offset, sort="_id asc")
    params[key] = json.dumps(selection)
    url = API + "datastore_search?" + urlencode(params)
    page = fetch(url)
    total, rows = page["total"], page["records"]
    if (type(total) is not int or total < 0 or page["total_was_estimated"] is not False
            or page["resource_id"] != RESOURCE or page[key] != selection
            or page["offset"] != args.offset or page["limit"] != args.limit or page["sort"] != "_id asc"
            or not isinstance(rows, list) or len(rows) != max(0, min(args.limit, total - args.offset))
            or [f["id"] for f in page["fields"]] != COLUMNS):
        raise ValueError("incomplete or changed DataStore page")
    if not rows:
        if total:
            raise InvalidInput(f"Offset outside {total} matches")
        raise InvalidInput(f"No match in extract as at {stamp}. Licence status unknown.")
    last = 0
    results = []
    for row in rows:
        if type(row["_id"]) is not int or row["_id"] <= last:
            raise ValueError("unordered or duplicate records")
        last = row["_id"]
        results.append(licence_row(row, args.number))
    end = args.offset + len(rows)
    meta = provenance(url, OWNER, licence=licence, latest_data=stamp)
    meta.update(licence_url=licence_url, total=total, offset=args.offset, returned=len(rows),
                partial=len(rows) < total, next_offset=end if end < total else None,
                paging_finished=end == total, csv_metadata_url=SOURCE, warning=WARNING)
    return result_envelope(results, meta)


def run(argv):
    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        return lookup(query(argv), datetime.now(timezone.utc).date())
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, str(exc), exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError, TypeError) as exc:
        return fail(6, f"Cannot verify QBCC register: {exc}")


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"QBCC resource modified {meta['latest_data']} (zone unspecified) · {WARNING}")
        print(f"{meta['returned']} of {meta['total']} matches · offset {meta['offset']} · "
              f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
        for r in payload["results"]:
            print(f"QBCC {r['licence_number']} · {r['licensee']} · {r['licensee_type']}")
            print(f"  {r['grade']} · {r['licence_class']}")
            print(f"  Financial category: {r['financial_category'] or 'unknown'} · "
                  f"code {r['financial_code'] or 'unknown'}")
        print(f"\n{OWNER} · {meta['licence']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
