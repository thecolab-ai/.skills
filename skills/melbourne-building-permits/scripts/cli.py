#!/usr/bin/env python3
"""Search City of Melbourne building permit register entries."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
API = "https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/building-permits"
ZONE = "Australia/Melbourne"
TEXT = ("council_ref", "permit_number", "address", "permit_certificate_type")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def day(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD")
    return parsed


def term(value):
    value = value.strip()
    if not re.fullmatch(r"[\w .,'&()/#-]{1,150}", value) or "_" in value or not any(c.isalnum() for c in value):
        raise InputError("Supply plain text without wildcards or double quotes")
    return value


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--address", type=term, help="part of the register address")
    parser.add_argument("--permit", dest="permit_number", type=term)
    parser.add_argument("--council-ref", type=term)
    parser.add_argument("--since", type=day, help="first issue date YYYY-MM-DD")
    parser.add_argument("--until", type=day, help="last issue date YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100:
        raise InputError("Use a limit from 1 to 100")
    where = []
    if args.address:
        where.append(f'address like "%{args.address}%"')
    for key in ("council_ref", "permit_number"):
        if getattr(args, key):
            where.append(f'{key}="{getattr(args, key)}"')
    if args.since and args.until and args.since > args.until:
        raise InputError("Start date is after end date")
    if args.since:
        where.append(f"issue_date >= date'{args.since}'")
    if args.until:
        where.append(f"issue_date <= date'{args.until}'")
    if not where:
        raise InputError("Specify an address, permit, council reference or issue date filter")
    return args, API + "/records?" + urlencode({
        "where": " AND ".join(where), "limit": args.limit,
        "order_by": "issue_date desc,council_ref,permit_number,permit_certificate_type"})


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def validate(row, args):
    if (not isinstance(row, dict)
            or any(not isinstance(row[k], str) or not row[k].strip() for k in TEXT)
            or "desc_of_works" not in row
            or (row["desc_of_works"] is not None and not isinstance(row["desc_of_works"], str))):
        raise ValueError("Missing permit details")
    cost = row["estimated_cost_of_works"]
    if cost is not None and type(cost) is not int:
        raise ValueError("Invalid estimated cost")
    if row["rbs_number"] is not None and not isinstance(row["rbs_number"], str):
        raise ValueError("Invalid surveyor number")
    for field in ("commence_by_date", "completed_by_date"):
        if row[field] is not None:
            day(row[field])
    issued = day(row["issue_date"]) if row["issue_date"] is not None else None
    address_tokens = re.findall(r"[a-z0-9]+", args.address.casefold()) if args.address else []
    if ((args.since or args.until) and issued is None
            or args.since and issued < args.since or args.until and issued > args.until
            or any(token not in row["address"].casefold() for token in address_tokens)
            or args.council_ref and args.council_ref.casefold() != row["council_ref"].casefold()
            or args.permit_number and args.permit_number.casefold() != row["permit_number"].casefold()):
        raise ValueError("Register returned entries outside the filter")
    return issued


def read(argv, now=None):
    meta = provenance(API, "City of Melbourne", licence="CC BY 4.0")
    try:
        args, url = query(argv)
        now = now or datetime.now(timezone.utc)
        today = now.astimezone(ZoneInfo(ZONE)).date()
        info = fetch(API)
        if info["dataset_id"] != "building-permits":
            raise ValueError("Wrong dataset")
        updated = datetime.fromisoformat(info["metas"]["default"]["data_processed"].replace("Z", "+00:00"))
        if updated.utcoffset() is None or updated > now + timedelta(minutes=5):
            raise ValueError("Invalid processing time")
        warnings = []
        if now - updated > timedelta(days=7):
            warnings.append("Dataset last processed over seven days ago. Recent entries may be missing.")
        meta.update(source_url=url, latest_data=updated.isoformat(), time_zone=ZONE, currency="AUD",
                    warnings=warnings, note="Register entries can repeat works and costs across certificates.")
        page = fetch(url)
        total, rows = page["total_count"], page["results"]
        if type(total) is not int or total < 0 or not isinstance(rows, list) or len(rows) != min(total, args.limit):
            raise ValueError("Incomplete register page")
        if not rows:
            warnings.append("No entries listed for this search. Check spelling, identifiers and dates.")
        dates = [validate(r, args) for r in rows]
        if dates != sorted(dates, key=lambda d: (d is not None, d or date.min), reverse=True):
            raise ValueError("Unexpected issue date order")
        dated = [d for d in dates if d is not None]
        if dated and dated[0] > today:
            warnings.append("Future issue dates appear in these records. Verify with the City before relying on them.")
        meta.update(total=total, returned=len(rows), partial=total > len(rows), paging_complete=total == len(rows))
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid Melbourne register data: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Melbourne | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Processed {meta['latest_data']} | dates in {ZONE} | {meta['note']}")
        print(f"{meta['returned']} of {meta['total']} entries", "(partial)" if meta["partial"] else "")
        for warning in meta["warnings"]:
            print(warning)
        for row in data["results"]:
            cost = row["estimated_cost_of_works"]
            print(f"{row['issue_date'] or 'unknown'} | {row['council_ref']} | {row['permit_number']} | {row['permit_certificate_type']}")
            print(f"{row['address']} | {row['desc_of_works'] or 'unknown'} | estimate AUD {cost if cost is not None else 'unknown'}")
            print(f"Commence by {row['commence_by_date'] or 'unknown'} | complete by {row['completed_by_date'] or 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
