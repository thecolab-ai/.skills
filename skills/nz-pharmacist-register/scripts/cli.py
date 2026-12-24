#!/usr/bin/env python3
"""Read the Pharmacy Council of New Zealand public pharmacist search."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Pharmacy Council of New Zealand"
SOURCE = "https://pharmacycouncil.org.nz/search-register/"
HOST = "api2.pharmacycouncil.org.nz"
API = f"https://{HOST}/public_register/v1"
NOTICE = ("Search coverage and register update time unknown. Registration date is historical. "
          "Confirm the current entry and conditions with the Council.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(path, **params):
    url = f"{API}/{path}?" + urlencode(params)
    payload = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=12, max_bytes=500_000)
    if (not isinstance(payload, dict) or set(payload) != {"status", "details"}
            or payload["status"] != "ok" or not isinstance(payload["details"], dict)):
        raise ValueError("Unexpected Pharmacy Council response")
    return payload["details"]


def text(value, optional=False):
    if not isinstance(value, str) or "\ufffd" in value or any(ord(c) < 32 and c not in "\r\n\t" for c in value):
        raise ValueError("Unreadable pharmacist field")
    if optional and not value.strip():
        return None
    if not value.strip():
        raise ValueError("Missing pharmacist field")
    return value.strip()


def candidates(query, number):
    data = fetch("search", query=query)
    if set(data) != {"results"} or not isinstance(data["results"], list):
        raise ValueError("Changed search structure or pagination")
    seen, matches = set(), []
    for entry in data["results"]:
        rid = entry["id"]
        if type(rid) is not int or rid <= 0 or rid in seen:
            raise ValueError("Missing or repeated registration number")
        seen.add(rid)
        name = text(entry["fullname"])
        if not number or str(rid) == query:
            matches.append(dict(number=str(rid), name=name))
    if not matches:
        raise Invalid("No matching entry returned. This cannot establish registration status.")
    return matches, len(seen)


def details(row, today):
    record = fetch("lookup", id=row["number"])
    if (type(record["id"]) is not int or str(record["id"]) != row["number"]
            or text(record["fullname"]) != row["name"]):
        raise ValueError("Register detail does not match the selected search entry")
    value = text(record["regdate"])
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
        raise ValueError("Unexpected registration date")
    registered = datetime.strptime(value, "%d/%m/%Y").date()
    if registered > today:
        raise ValueError("Future registration date")
    row.update(registration_date=registered.isoformat(), listed_status=text(record["status"]),
               scopes=text(record["scopeofpractice"]), conditions=text(record["conditions"], optional=True))


def run(argv):
    info = provenance(SOURCE, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="first or last name search, at least two characters")
    group.add_argument("--number", help="exact registration number")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        by_number = args.number is not None
        query = (args.number if by_number else args.name).strip()
        if by_number:
            if not re.fullmatch(r"[1-9][0-9]{1,9}", query):
                raise Invalid("Supply the displayed numeric registration number")
        elif not 2 <= len(query) <= 100 or not any(c.isalpha() for c in query) or not query.isprintable():
            raise Invalid("Supply 2 to 100 characters of a pharmacist name")
        rows, count = candidates(query, by_number)
        if len(rows) == 1:
            details(rows[0], nztime.now().date())
        info = provenance(SOURCE, OWNER)
        info.update(returned=len(rows), displayed_matches=count, total=None, paging_complete=None,
                    register_updated=None, details_included=len(rows) == 1, notice=NOTICE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify pharmacist entry: {exc}", info)


def main(argv):
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, SOURCE, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "returned from", meta["displayed_matches"], "displayed.", NOTICE)
        if not meta["details_included"]:
            print("Multiple entries. Use --number to check an individual entry.")
        for row in out["results"]:
            print(row["number"], row["name"])
            if meta["details_included"]:
                print("Registered", row["registration_date"], "|", row["listed_status"])
                print("Scopes", row["scopes"], "| Conditions", row["conditions"] or "unknown")
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
