#!/usr/bin/env python3
"""Read ACT property developer licence records by name or identifier."""
import html
import unicodedata
import argparse
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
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
DATASET = "f43m-3jzy"
FIELDS = ("registered_business_name", "business_trading_name", "abn", "acn", "licence_number",
          "term_of_licence", "status", "conditions", "regulatory_action")
NUMBERS = {"licence_number": 11, "abn": 11, "acn": 9}
URL = f"https://{HOST}/resource/{DATASET}.json?$select={','.join(FIELDS)},%3Aid,%3Aupdated_at&$limit=1001"
VIEW = f"https://{HOST}/api/views/{DATASET}.json"
OWNER = "ACT Government"
LICENCE = "ACT Government. No dataset-specific licence stated."
NOTICE = ("Access Canberra property developer snapshot. Missing fields are unknown. Regulatory text may "
          "concern associated entities. No finding of compliance, project approval or builder licensing.")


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
    if view["id"] != DATASET or view["attribution"] != OWNER:
        raise ValueError("Unexpected register")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated - now > timedelta(minutes=5):
        raise ValueError("Future snapshot update")
    columns = {c["fieldName"]: c["cachedContents"] for c in view["columns"]}
    size = int(columns["licence_number"]["non_null"])
    if not 0 <= size <= 1000 or int(columns["licence_number"]["null"]) != 0:
        raise ValueError("Missing licence numbers or unexpected register size")
    for field in FIELDS:
        if int(columns[field]["non_null"]) + int(columns[field]["null"]) != size:
            raise ValueError("Inconsistent metadata counts")
    return updated, {key: int(columns[key]["non_null"]) for key in FIELDS}


def number(field, value):
    digits = value.replace(" ", "")
    if not re.fullmatch(r"[0-9]{%d}" % NUMBERS[field], digits):
        raise ValueError(f"Expected {NUMBERS[field]} digits for {field}")
    return digits


def parse(data, updated, counts, today):
    if not isinstance(data, list) or len(data) != counts["licence_number"]:
        raise ValueError("Incomplete developer register")
    for field in FIELDS:
        if sum(r.get(field) is not None for r in data) != counts[field]:
            raise ValueError(f"Missing or unexpected {field} values")
    ids, licences = set(), set()
    rows = []
    for item in data:
        identity = item[":id"]
        if not isinstance(identity, str) or not identity.strip() or identity in ids:
            raise ValueError("Missing or repeated portal ID")
        ids.add(identity)
        stamp = datetime.fromisoformat(item[":updated_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp >= updated + timedelta(seconds=1):
            raise ValueError("Row time disagrees with snapshot date")
        row = {k: item.get(k) for k in FIELDS}
        for key, value in row.items():
            if value is not None and (not isinstance(value, str) or not value.strip() or "\ufffd" in value):
                raise ValueError(f"Invalid {key} value")
            if key in NUMBERS and value is not None:
                row[key] = number(key, value)
        if not all(row[k] for k in ("licence_number", "registered_business_name", "status", "term_of_licence")):
            raise ValueError("Missing licence, business, status or expiry")
        if row["licence_number"] in licences:
            raise ValueError("Repeated licence number")
        licences.add(row["licence_number"])
        expiry = datetime.strptime(row["term_of_licence"], "%Y-%m-%d").date()
        row["past_expiry_date"] = expiry < today and row["status"].strip().casefold() == "active"
        rows.append(row)
    return rows


def folded(text):
    return plain(text)


def lookup(args, meta):
    if args.name is not None:
        term = folded(args.name)
        if not term:
            raise InputError("Supply part of the business or trading name")
    else:
        key = next(k for k in NUMBERS if getattr(args, k) is not None)
        try:
            term = number(key, getattr(args, key))
        except ValueError as exc:
            raise InputError(str(exc)) from exc
    updated, counts = metadata(fetch(VIEW), datetime.now(timezone.utc))
    if datetime.now(timezone.utc) - updated > timedelta(hours=72):
        meta["notice"] = "Snapshot over 72 hours old. " + meta["notice"]
    meta["latest_data"] = updated.isoformat().replace("+00:00", "Z")
    time.sleep(1)
    data = fetch(URL)
    now = datetime.now(timezone.utc)
    rows = parse(data, updated, counts, now.astimezone(ZoneInfo("Australia/Sydney")).date())
    past = [r["licence_number"] for r in rows if r.pop("past_expiry_date")]
    if past:
        meta["notice"] += " Past expiry in register (" + str(len(past)) + "): " + ", ".join(past) + ". Current status unknown."
    if args.name is not None:
        matches = [r for r in rows if term in folded(r["registered_business_name"])
                   or term in folded(r["business_trading_name"])]
    else:
        matches = [r for r in rows if term == r[key]]
    meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), register_total=len(rows),
                matched=len(matches), paging_complete=True, expiry_timezone="Australia/Sydney")
    if not rows:
        meta["notice"] += " No licences listed. Current licensing status is unknown."
    elif not matches:
        raise InputError("No matching entry in this snapshot. Some identifiers and trading names are absent.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="part of the registered business or trading name")
    group.add_argument("--licence", dest="licence_number", help="exact developer licence number")
    group.add_argument("--abn", help="11-digit Australian Business Number")
    group.add_argument("--acn", help="9-digit Australian Company Number")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(notice=NOTICE, metadata_url=VIEW)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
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
        print(f"{OWNER} · {LICENCE}\n{URL}\nSnapshot {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['register_total']} entries · {meta['notice']}")
        for row in payload["results"]:
            print(f"\n{row['registered_business_name']} · trading name {row['business_trading_name'] or 'unknown'}")
            print(f"Licence {row['licence_number']} · {row['status']} · expiry {row['term_of_licence']} ACT")
            print(f"ABN {row['abn'] or 'unknown'} · ACN {row['acn'] or 'unknown'}")
            print(f"Conditions · {row['conditions'] or 'unknown'}")
            print(f"Regulatory action · {row['regulatory_action'] or 'unknown'}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
