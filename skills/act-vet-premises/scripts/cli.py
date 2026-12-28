#!/usr/bin/env python3
"""Look up ACT veterinary premises in the published Board register."""
import html
import re
import unicodedata
import argparse
from collections import Counter
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
DATASET = "5g9m-zdfa"
REQUIRED = ("reg_no", "suburb", "current_premise_name", "category", "conditions", "registration_expiry_date")
FIELDS = (*REQUIRED, "premise_address", "radiation_licence")
URL = f"https://{HOST}/resource/{DATASET}.json?$select={','.join(FIELDS)},%3Aid,%3Aupdated_at&$limit=501"
VIEW = f"https://{HOST}/api/views/{DATASET}.json"
OWNER = "ACT Veterinary Practitioners Board"
LICENCE = "© ACT Government (TCCS), CC BY 4.0. Selected, filtered and reformatted."
NOTICE = ("Published premises register only. Current standing, opening hours, availability and individual "
          "registrations unknown. Suburb is as listed, including mobile services. Numbers can repeat.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True))


def metadata(view, now):
    if view["id"] != DATASET or view["license"]["name"] != "Creative Commons Attribution 4.0 International":
        raise ValueError("Unexpected register or licence")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated - now > timedelta(minutes=5):
        raise ValueError("Future snapshot update")
    columns = {c["fieldName"]: c["cachedContents"] for c in view["columns"]}
    if any(not re.fullmatch("[0-9]+", columns[key][field])
           for key in FIELDS for field in ("non_null", "null") if field in columns[key]):
        raise ValueError("Invalid column count")
    counts = {key: int(columns[key]["non_null"]) for key in FIELDS}
    size = counts["reg_no"]
    if (not 0 <= size <= 500
            or any(counts[key] != size for key in REQUIRED)
            or any(not 0 <= count <= size
                   or (("null" in columns[key] or size == 0)
                       and count + int(columns[key]["null"]) != size)
                   for key, count in counts.items())):
        raise ValueError("Missing or unexpected row count")
    return updated, counts


def parse(data, updated, counts, today):
    if not isinstance(data, list) or len(data) != counts["reg_no"]:
        raise ValueError("Incomplete register")
    # The portal has been recorded answering a populated register with no rows and zero counts.
    if not data:
        raise ValueError("The portal returned an empty register, which cannot be confirmed")
    seen = set()
    rows = []
    for item in data:
        identity = item[":id"]
        if not isinstance(identity, str) or not identity.strip() or identity in seen:
            raise ValueError("Missing or duplicate portal row ID")
        seen.add(identity)
        stamp = datetime.fromisoformat(item[":updated_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp >= updated + timedelta(seconds=1):
            raise ValueError("Row time disagrees with snapshot date")
        row = {key: item.get(key) for key in FIELDS}
        if any(value is not None and (not isinstance(value, str) or not value.strip())
               for value in row.values()):
            raise ValueError("Unexpected register field")
        expiry = datetime.strptime(row["registration_expiry_date"], "%Y-%m-%dT00:00:00.000").date()
        row["past_expiry_date"] = expiry < today
        row["registration_expiry_date"] = expiry.isoformat()
        rows.append(row)
    if any(sum(row[key] is not None for row in rows) != count for key, count in counts.items()):
        raise ValueError("Field counts disagree with register")
    return rows


def lookup(args, meta):
    value = args.suburb or args.number or args.name or ""
    term = value.strip().casefold() if args.number else plain(value)
    if not term:
        raise InputError("Supply a suburb, premise name fragment or registration number")
    updated, counts = metadata(fetch(VIEW), datetime.now(timezone.utc))
    if datetime.now(timezone.utc) - updated > timedelta(days=366):
        meta["notice"] = "Snapshot over 366 days old. " + meta["notice"]
    meta["latest_data"] = updated.isoformat().replace("+00:00", "Z")
    time.sleep(1)
    data = fetch(URL)
    now = datetime.now(timezone.utc)
    rows = parse(data, updated, counts, now.astimezone(ZoneInfo("Australia/Sydney")).date())
    past = [r["reg_no"] for r in rows if r.pop("past_expiry_date")]
    if past:
        meta["notice"] += " Past expiry in register (" + str(len(past)) + "): " + ", ".join(past) + ". Current status unknown."
    occurrences = Counter(row["reg_no"].casefold() for row in rows)
    matches = []
    for row in rows:
        number = row["reg_no"].casefold()
        if ((args.number and term == number) or (args.suburb and term == plain(row["suburb"]))
                or (args.name and term in plain(row["current_premise_name"]))):
            matches.append(dict(row, rows_with_number=occurrences[number]))
    meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), register_total=len(rows),
                matched=len(matches), paging_complete=True, expiry_timezone="Australia/Sydney")
    if not matches:
        raise InputError("No matching premise in this snapshot. Registration unknown.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--suburb", help="exact suburb")
    group.add_argument("--number", help="full premises registration number, including VP")
    group.add_argument("--name", help="part of the registered premises name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(notice=NOTICE, metadata_url=VIEW)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        payload = error_envelope(6, f"Cannot verify register snapshot: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{URL}\nSnapshot {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['register_total']} rows · {meta['notice']}")
        for row in payload["results"]:
            print(f"{row['current_premise_name']} · {row['reg_no']} (rows with number {row['rows_with_number']}) · "
                  f"expires {row['registration_expiry_date']} Canberra time")
            print(f"  {row['premise_address'] or 'Address unknown'} · {row['suburb']}")
            print(f"  {row['category']} · radiation licence {row['radiation_licence'] or 'unknown'}")
            print(f"  Conditions · {row['conditions']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
