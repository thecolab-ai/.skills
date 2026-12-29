#!/usr/bin/env python3
"""Find South Australian parliamentary bills and motions in SALT."""
import argparse
from collections import Counter
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "prod-internet-salt-functionapp.azurewebsites.net"
SEARCH = "https://" + HOST + "/api/SearchByKeyword/"
TRACKER = "https://salt.parliament.sa.gov.au"
OWNER = "Parliament of South Australia"
TERMS = "No open licence identified for SALT"
HOUSES = {"HA": "House of Assembly", "LC": "Legislative Council"}
SCOPE = ("SALT keyword hits only. Matches may be outside the title. No independent total or "
         "status update timestamp. Coverage before the 48th Parliament's third session may be incomplete.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_record(record, today):
    required = {"resultId", "fullHouse", "session", "house", "type", "title", "dateIntroduced", "status", "billNumber"}
    if not isinstance(record, dict) or not required.issubset(record):
        raise ValueError("Missing SALT fields")
    key = record["resultId"]
    kind, house = record["type"], record["house"]
    title, session = record["title"], record["session"]
    if (type(key) is not int or key <= 0 or kind not in ("Bill", "Motion")
            or not isinstance(house, str) or HOUSES.get(house) != record["fullHouse"] or house not in HOUSES
            or not isinstance(session, str) or not re.fullmatch(r"\d+[a-z]{2}/\d+[a-z]{2}", session)
            or title is not None and (not isinstance(title, str) or "\ufffd" in title)):
        raise ValueError("Invalid SALT record identifier, House, session or title")
    number, status = record["billNumber"], record["status"]
    if (type(number) is not int or (number <= 0 if kind == "Bill" else number != -1)
            or status is not None and (not isinstance(status, str) or "\ufffd" in status)):
        raise ValueError("Invalid SALT bill number or status")
    stamp = record["dateIntroduced"]
    introduced = None
    if stamp not in (None, "0001-01-01T00:00:00"):
        if not isinstance(stamp, str) or "T" not in stamp:
            raise ValueError("Invalid introduction date")
        day = datetime.fromisoformat(stamp).date()
        if day > today or day.year < 1857:
            raise ValueError("Unexpected introduction date")
        introduced = day.isoformat()
    return dict(title=(title or "").strip() or None, kind=kind, session=session, house=house,
                house_name=HOUSES[house], bill_number=number if kind == "Bill" else None,
                introduced=introduced, published_status=(status or "").strip() or None,
                url=f"{TRACKER}/{kind.lower()}/{key}")


def parse(records, today, skipped=None):
    if not isinstance(records, list):
        raise ValueError("Expected a SALT results array")
    if skipped is None:
        skipped = []
    parsed, rows = [], []
    for pos, record in enumerate(records, 1):
        try:
            parsed.append((pos, parse_record(record, today)))
        except ValueError as exc:
            skipped.append(dict(row=pos, reason=str(exc)))
    counts = Counter(row["url"] for _, row in parsed)
    for pos, row in parsed:
        if counts[row["url"]] > 1:
            skipped.append(dict(row=pos, url=row["url"], reason="Repeated SALT record"))
        else:
            rows.append(row)
    if not records:
        raise ValueError("SALT returned an empty list with no count or message, so no hits cannot be confirmed")
    if not rows:
        raise ValueError("No verifiable SALT records")
    return sorted(rows, key=lambda row: row["introduced"] or "", reverse=True)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    search = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False)
    search.add_argument("keywords", help="one or more keywords in quotes")
    search.add_argument("--house", choices=HOUSES)
    search.add_argument("--kind", choices=("bill", "motion"))
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--offset", type=int, default=0)
    search.add_argument("--json", action="store_true")
    url = SEARCH
    try:
        args = parser.parse_args(argv)
        words = args.keywords.split()
        if not words or not 2 <= len(args.keywords.strip()) <= 120 or not any(c.isalnum() for c in args.keywords):
            raise InputError("Supply 2–120 characters including at least one letter or digit")
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InputError("Use --limit 1–100 and a nonnegative --offset")
        url += "?" + urlencode({"keywords": words}, doseq=True)
        records = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=3_000_000, same_page=True))
        skipped = []
        rows = parse(records, datetime.now(ZoneInfo("Australia/Adelaide")).date(), skipped)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Adelaide timezone data", provenance(url, OWNER, licence=TERMS))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    matches = [r for r in rows if (not args.house or args.house == r["house"])
               and (not args.kind or args.kind == r["kind"].lower())]
    results = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(results)
    meta = provenance(url, OWNER, licence=TERMS, latest_data=rows[0]["introduced"])
    meta.update(total=len(records), skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                matched=len(matches), returned=len(results), scope=SCOPE,
                paging_complete=None, next_offset=end if end < len(matches) else None,
                offset=args.offset, time_zone="Australia/Adelaide")
    warnings = []
    if not results:
        warnings.append("No rows in this selection. Check House, kind and offset.")
    if any(row["title"] is None for row in rows):
        warnings.append("SALT omits some titles. Use the record links to identify untitled entries.")
    if skipped:
        warnings.append("Partial results. Some SALT records could not be verified.")
    if any(row["introduced"] is None for row in rows):
        warnings.append("Some introduction dates are unknown. Undated records sort last.")
    if any(row["published_status"] is None for row in results):
        warnings.append("SALT omits some statuses. Treat them as unknown.")
    if warnings:
        meta["warnings"] = warnings
    if not results:
        if skipped:
            return error_envelope(6, "No verified match in partial SALT results", meta)
        return error_envelope(2, "No SALT hits for this keyword, filter or offset", meta)
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], data["meta"]["source_url"], data["meta"]["retrieved_at"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['returned']} shown, {meta['matched']} matched in {meta['total']} SALT hits.")
        print(SCOPE)
        for warning in meta.get("warnings", []):
            print(warning)
        for gap in meta["skipped"]:
            print("Skipped", gap)
        for row in data["results"]:
            number = f" {row['bill_number']}" if row["kind"] == "Bill" else ""
            print(f"{row['introduced'] or 'unknown'} | {row['session']} | {row['house_name']} | "
                  f"{row['kind']}{number} | {row['title'] or 'untitled'} | {row['published_status'] or 'unknown'}")
            print(row["url"])
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
