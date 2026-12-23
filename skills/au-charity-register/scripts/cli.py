#!/usr/bin/env python3
"""Read ACNC registered charity rows from the weekly data.gov.au extract."""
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

OWNER = "Australian Charities and Not-for-profits Commission"
API = "https://data.gov.au/data/api/3/action/"
SOURCE = API + "package_show?id=acnc-register"
RESOURCE = "8fb32972-24e9-4c95-885e-7140be51be8a"
STATES = "ACT NSW NT QLD SA TAS VIC WA".split()
DATES = ("Registration_Date", "Date_Organisation_Established")
COLUMNS = ["_id", "ABN", "Charity_Legal_Name", *DATES, "Charity_Size",
           *("Operates_in_" + code for code in STATES)]
WARNING = ("Weekly registered charity subset. Records and fields can be withheld. "
           "Current registration and tax deductibility unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--abn", help="eleven digits, spaces optional")
    group.add_argument("--name", help="full-text keywords in legal name")
    parser.add_argument("--limit", type=int, default=10, help="1–50 rows")
    parser.add_argument("--offset", type=int, default=0, help="skip this many matches")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 50 or not 0 <= args.offset < 1_000_000:
        raise InvalidInput("Require limit 1–50 and offset 0–999999")
    if args.abn is not None:
        args.abn = args.abn.replace(" ", "")
        if not re.fullmatch("[0-9]{11}", args.abn):
            raise InvalidInput("ABN requires eleven digits")
        return args, "filters", {"ABN": args.abn}
    name = args.name.strip()
    if not name.isprintable() or not any(c.isalnum() for c in name) or len(name) > 160:
        raise InvalidInput("Supply legal name keywords (up to 160 printable characters)")
    return args, "q", {"Charity_Legal_Name": name}


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"data.gov.au"}, timeout=15, max_bytes=1_000_000)
    if data["success"] is not True or not isinstance(data["result"], dict):
        raise ValueError("CKAN action unsuccessful")
    return data["result"]


def snapshot(today):
    package = fetch(SOURCE)
    resource, = (r for r in package["resources"] if r["id"] == RESOURCE)
    if (package["id"] != "b050b242-4487-4306-abf5-07ca073e5594" or resource["format"] != "CSV"
            or resource["datastore_active"] is not True
            or resource["datastore_contains_all_records_of_source_file"] is not True):
        raise ValueError("searchable register missing or incomplete")
    stamp = resource["last_modified"]
    if not isinstance(stamp, str) or not -1 <= (today - datetime.fromisoformat(stamp).date()).days <= 10:
        raise ValueError("weekly CSV date missing, stale or future-dated")
    if not package["license_title"] or not package["license_url"]:
        raise ValueError("missing data licence")
    return stamp, package["license_title"], package["license_url"]


def charity(row, abn):
    identifier = row["ABN"]
    name = row["Charity_Legal_Name"]
    if identifier is not None and not re.fullmatch("[0-9]{11}", identifier):
        raise ValueError("invalid ABN field")
    if (abn and abn != identifier) or (not identifier and not name):
        raise ValueError("missing or unexpected identity")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise ValueError("invalid charity name")
    size = row["Charity_Size"]
    flags = {state: row["Operates_in_" + state] for state in STATES}
    if size not in ("Small", "Medium", "Large", None) or any(x not in ("Y", None) for x in flags.values()):
        raise ValueError("unexpected size or operating location flag")
    registered, established = [
        datetime.strptime(row[key], "%d/%m/%Y").date().isoformat() if row[key] is not None else None
        for key in DATES
    ]
    return dict(abn=identifier, legal_name=name, registration_date=registered,
                established_date=established, size=size, operates_in=flags)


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
        raise InvalidInput(f"No match in CSV updated {stamp}. Registration unknown. Records may be withheld.")
    last = 0
    results = []
    for row in rows:
        if type(row["_id"]) is not int or row["_id"] <= last:
            raise ValueError("unordered or duplicate records")
        last = row["_id"]
        results.append(charity(row, args.abn))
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
        return fail(6, f"Cannot verify ACNC extract: {exc}")


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"ACNC CSV updated {meta['latest_data']} (zone unspecified) · {WARNING}")
        print(f"{meta['returned']} of {meta['total']} matches · offset {meta['offset']} · "
              f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
        for r in payload["results"]:
            print(f"{r['legal_name'] or 'Name unknown'} · ABN {r['abn'] or 'unknown'} · {r['size'] or 'size unknown'}")
            print(f"  Registered {r['registration_date'] or 'unknown'} · established {r['established_date'] or 'unknown'}")
            print("  Operations " + " ".join(f"{k}={v or '?'}" for k, v in r['operates_in'].items()))
        print(f"\n{OWNER} · {meta['licence']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
