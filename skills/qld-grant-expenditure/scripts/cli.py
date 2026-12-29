#!/usr/bin/env python3
"""Read one search page of annual Queensland Government Investment Portal expenditure."""
import argparse
import time
from datetime import datetime
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.qld.gov.au"
SLUG = "queensland-government-investment-portal-expenditure-data-consolidated-view"
URL = "https://www.data.qld.gov.au/dataset/" + SLUG
API = "https://www.data.qld.gov.au/api/3/action/"
OWNER = "Queensland Treasury"
LICENCE = "CC BY 4.0"
SIZE = 25
AMOUNT = "Financial year expenditure"
AGREEMENT = "Total funding under this agreement to date"
KEYS = ("_id", "Funding agency", "Program title", "Sub-program title", "Legal entity name",
        "Service provider name", "Recipient type", "Service delivery LGA", "Statewide", "Purpose",
        "Assistance type1", "Funding source", "Funding use", AMOUNT, AGREEMENT,
        "Total funding under this agreement notes")
NOTICE = ("Historical cash expenditure in AUD. Search covers all indexed fields, including fields "
          "not displayed. Some data is aggregated for privacy. Agreement totals may span years.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def verify(ok):
    if not ok:
        raise ValueError("Unexpected QGIP data")


def get(action, params):
    url = API + action + "?" + urlencode(params)
    payload = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000, same_page=True))
    verify(payload["success"] is True and "error" not in payload and isinstance(payload["result"], dict))
    return payload["result"]


def resource(package, year):
    verify(package["name"] == SLUG and package["license_id"] == "CC-BY-4.0"
           and len(package["resources"]) == package["num_resources"] > 0)
    label = year + " consolidated QGIP expenditure"
    candidates = [r for r in package["resources"] if r["name"].strip().startswith(year)]
    if not candidates:
        raise Invalid(f"No consolidated resource listed for {year}")
    item, = candidates
    verify(item["name"].strip() == label and item["format"] == "CSV" and item["datastore_active"] is True
           and re.fullmatch(r"[a-f0-9-]{36}", item["id"]))
    datetime.fromisoformat(item["last_modified"])
    return item


def records(data, rid, query, offset):
    verify(data["resource_id"] == rid and data["q"] == query and data["offset"] == offset
           and data["limit"] == SIZE and data["sort"] == "_id asc" and data["total_was_estimated"] is False)
    fields = [f["id"] for f in data["fields"]]
    verify(len(set(fields)) == len(fields) and set(KEYS).issubset(fields))
    types = {f["id"]: f["type"] for f in data["fields"]}
    verify(all(types[k] in ("text", "numeric") for k in (AMOUNT, AGREEMENT)))
    total, rows = data["total"], data["records"]
    verify(type(total) is int and total >= 0 and isinstance(rows, list)
           and len(rows) == max(0, min(SIZE, total - offset)))
    if total and offset >= total:
        raise Invalid("Page outside search results")
    results = []
    previous = 0
    for row in rows:
        index = row["_id"]
        verify(type(index) is int and index > previous)
        previous = index
        for key in (AMOUNT, AGREEMENT):
            value = row[key]
            if value is not None:
                if types[key] == "text":
                    verify(isinstance(value, str))
                else:
                    verify(type(value) in (float, int) and math.isfinite(value))
        verify(all(row[k] is None or isinstance(row[k], str) for k in KEYS[1:] if k not in (AMOUNT, AGREEMENT)))
        results.append({k: row[k] for k in KEYS})
    return total, results


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="financial year from 2021-22, in YYYY-YY form")
    parser.add_argument("keyword", help="portal full-text search across the record")
    parser.add_argument("--page", type=int, default=1, help="one-based page of 25")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        year, query = args.year, args.keyword.strip()
        if (not re.fullmatch(r"20\d\d-\d\d", year) or year < "2021-22"
                or int(year[-2:]) != (int(year[:4]) + 1) % 100):
            raise Invalid("Use consecutive financial years from 2021-22")
        if not any(c.isalnum() for c in query) or len(query) > 160 or not 1 <= args.page <= 100000:
            raise Invalid("Use a keyword of up to 160 characters and a positive page number up to 100000")
        item = resource(get("package_show", {"id": SLUG}), year)
        offset = (args.page - 1) * SIZE
        params = dict(resource_id=item["id"], q=query, sort="_id asc", limit=SIZE, offset=offset)
        time.sleep(10)
        total, rows = records(get("datastore_search", params), item["id"], query, offset)
        more = offset + len(rows) < total
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=year)
        meta.update(resource_url=URL + "/resource/" + item["id"], resource_modified=item["last_modified"],
                    query=query, total=total, page=args.page, returned=len(rows), currency="AUD",
                    paging_complete=not more and (offset == 0 or not total), next_page=args.page + 1 if more else None,
                    notice=NOTICE if total else NOTICE + " No match in this file. Other payments unknown.")
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, AttributeError):
        code, message = 6, "Cannot verify the consolidated resource, page, columns or amounts"
    return error_envelope(code, message, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Queensland Treasury | CC BY 4.0 | {latest_data} | retrieved {retrieved_at}\n"
              "{resource_url}\nPage {page}, {returned} of {total} matches".format(**meta))
        if not meta["paging_complete"]:
            print("Partial results.", f"Next page {meta['next_page']}" if meta["next_page"] else "Last page.")
        print(meta["notice"])
        for row in data["results"]:
            print()
            for key, value in row.items():
                print(key, "—", "unknown" if value in ("", None) else value)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
