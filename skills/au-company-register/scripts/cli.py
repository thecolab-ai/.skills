#!/usr/bin/env python3
"""Read ASIC company name rows from the weekly data.gov.au extract."""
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

OWNER = "Australian Securities and Investments Commission"
API = "https://data.gov.au/data/api/3/action/"
PACKAGE = "7b8656f9-606d-4337-af29-66b89b2eeefb"
SOURCE = API + "package_show?id=" + PACKAGE
RESOURCE = "5c3914e6-413e-4a2c-b890-bf8efe3eabf2"
PAGE = 100
DATES = ("Date of Registration", "Date of Deregistration", "Current Name Start Date")
FIELDS = ("Company Name", "ACN", "ABN", "Status", "Current Name Indicator", "Current Name", *DATES)


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--acn", help="nine digits including leading zeros")
    group.add_argument("--abn", help="eleven digits")
    group.add_argument("--name", help="exact company name including legal suffix")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.name is not None:
        name = args.name.strip().upper()
        if not name or len(name) > 250 or not name.isprintable():
            raise InvalidInput("Supply a company name of 1–250 printable characters")
        return {"Company Name": name}
    key, raw, size = ("ACN", args.acn, 9) if args.acn is not None else ("ABN", args.abn, 11)
    value = raw.replace(" ", "")
    if len(value) != size or not re.fullmatch("[0-9]+", value):
        raise InvalidInput(f"{key} must have {size} digits")
    return {key: value}


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"data.gov.au"}, timeout=15, max_bytes=1_000_000)
    if data["success"] is not True or not isinstance(data["result"], dict):
        raise ValueError("CKAN action unsuccessful")
    return data["result"]


def snapshot(today):
    package = fetch(SOURCE)
    resource, = (r for r in package["resources"] if r["id"] == RESOURCE)
    if (package["id"] != PACKAGE or resource["format"] != "CSV"
            or resource["name"] != "Company Dataset - Current"
            or resource["datastore_active"] is not True
            or resource["datastore_contains_all_records_of_source_file"] is not True):
        raise ValueError("current searchable extract missing or incomplete")
    stamp = datetime.strptime(resource["description"], "Company Dataset extract as at %d/%m/%Y %H:%M")
    if not -1 <= (today - stamp.date()).days <= 10:
        raise ValueError("weekly extract is stale or future-dated")
    if not package["license_title"] or not package["license_url"]:
        raise ValueError("missing data licence")
    return stamp.isoformat(timespec="minutes"), package["license_title"], package["license_url"]


def parse_row(record, filters):
    row = {field: record[field] for field in FIELDS}
    if any(v is not None and not isinstance(v, str) for v in row.values()):
        raise ValueError("unexpected company field type")
    if row["ABN"] == "0":
        row["ABN"] = None
    if row["Date of Registration"] == "":
        row["Date of Registration"] = None
    if (not all(row[k] == v for k, v in filters.items())
            or not re.fullmatch("[0-9]{9}", row["ACN"] or "")
            or (row["ABN"] is not None and not re.fullmatch("[0-9]{11}", row["ABN"]))
            or not (row["Company Name"] or "").strip() or not (row["Status"] or "").strip()
            or row["Current Name Indicator"] not in (None, "Y")):
        raise ValueError("invalid or unrelated company record")
    for field in DATES:
        if row[field] is not None:
            row[field] = datetime.strptime(row[field], "%d/%m/%Y").date().isoformat()
    return row


def lookup(filters, today):
    stamp, licence, licence_url = snapshot(today)
    rows = []
    total = None
    last_id = 0
    for page in range(5):
        url = API + "datastore_search?" + urlencode(dict(
            resource_id=RESOURCE, filters=json.dumps(filters), limit=PAGE, offset=len(rows), sort="_id asc"))
        if not page:
            first_url = url
        data = fetch(url)
        if total is None:
            total = data["total"]
        records = data["records"]
        if (type(total) is not int or total < 0 or data["total"] != total
                or data["total_was_estimated"] is not False or data["filters"] != filters
                or data["resource_id"] != RESOURCE or data["offset"] != len(rows)
                or data["sort"] != "_id asc" or data["limit"] != PAGE
                or not isinstance(records, list) or len(records) != min(PAGE, total - len(rows))
                or not set(FIELDS).issubset({field["id"] for field in data["fields"]})):
            raise ValueError("incomplete or changed DataStore response")
        if not total:
            raise InvalidInput(f"No exact match in the {stamp} extract. Registration unknown.")
        for record in records:
            if type(record["_id"]) is not int or record["_id"] <= last_id:
                raise ValueError("duplicate or unordered page")
            last_id = record["_id"]
            rows.append(parse_row(record, filters))
        if len(rows) == total:
            meta = provenance(first_url, OWNER, licence=licence, latest_data=stamp)
            meta.update(licence_url=licence_url, total=total, complete=True, pages=page + 1,
                        extract_url=SOURCE, extract_timezone="unspecified", filters=filters)
            return result_envelope(rows, meta)
    raise ValueError("over 500 matching name rows, incomplete lookup")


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
        return fail(6, f"Cannot verify ASIC extract: {exc}")


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"ASIC extract {meta['latest_data']} (zone unspecified) · all {meta['total']} matching name rows")
        for row in payload["results"]:
            print()
            for field, value in row.items():
                print(f"{field}: {value if value is not None else '—'}")
        print(f"\n{OWNER} · {meta['licence']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
