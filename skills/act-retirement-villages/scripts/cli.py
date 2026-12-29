#!/usr/bin/env python3
"""Read ACT retirement village listings supplied to Access Canberra."""
import html
import unicodedata
import argparse
from collections import Counter
import re
from datetime import datetime, timedelta, timezone
import json
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
import sys
import time

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
DATASET = "7qrk-iwxd"
FIELDS = ("suburb", "village_name", "address", "phone_number", "website", "operator")
URL = f"https://{HOST}/resource/{DATASET}.json?$select={','.join(FIELDS)},%3Aid,%3Aupdated_at&$limit=201"
VIEW = f"https://{HOST}/api/views/{DATASET}.json"
OWNER = "Access Canberra"
LICENCE = "Village-supplied content. No dataset-specific licence stated."
NOTICE = ("Directory only. Listings and contacts unverified. Postcodes omitted due to source inconsistencies. "
          "Missing operators limit operator searches. Availability, costs and current legal status unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                        expect_json=True, accept="application/json,*/*")
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or query")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_key(text):
    # The directory uses both spaced initials and spaces after apostrophes.
    return plain(text).replace(".", "").replace(" ", "")


def metadata(view, now):
    if not isinstance(view, dict) or any(k in view for k in ("error", "next", "nextPage", "nextRecord")):
        raise ValueError("Incomplete directory metadata")
    if view["id"] != DATASET or view["attribution"] != OWNER:
        raise ValueError("Unexpected directory")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated - now > timedelta(minutes=5):
        raise ValueError("Future snapshot update")
    columns = {c["fieldName"]: c["cachedContents"] for c in view["columns"]}
    if any(not re.fullmatch(r"0|[1-9][0-9]*", str(columns[field][key]))
           for field in FIELDS for key in ("non_null", "null")):
        raise ValueError("Expected whole-number directory counts")
    size = sum(int(columns["village_name"][key]) for key in ("non_null", "null"))
    if not 0 <= size <= 200:
        raise ValueError("Unexpected directory size")
    for field in FIELDS:
        if int(columns[field]["non_null"]) + int(columns[field]["null"]) != size:
            raise ValueError("Inconsistent metadata counts")
    return updated, size, {key: int(columns[key]["non_null"]) for key in FIELDS}


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid directory value")
    return " ".join(value.split())


def listing(item, updated):
    stamp = datetime.fromisoformat(clean(item.get(":updated_at")).replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp >= updated + timedelta(seconds=1):
        raise ValueError("Row time disagrees with snapshot date")
    row = {k: clean(item[k]) if item.get(k) is not None else None for k in FIELDS}
    if not row["village_name"] or not row["suburb"]:
        raise ValueError("Missing village name or suburb")
    address = row.pop("address")
    row["street"] = None
    if address:
        pattern = r"(.+), " + re.escape(row["suburb"]) + r" ACT \d{4}"
        match = re.fullmatch(pattern, address, re.I)
        if not match:
            raise ValueError("Unrecognised address or suburb mismatch")
        row["street"] = match.group(1)
    return row


def parse(data, updated, size, counts):
    if not isinstance(data, list) or len(data) != size:
        raise ValueError("Incomplete village directory")
    items = [item if isinstance(item, dict) else {} for item in data]
    ids = Counter(" ".join(item[":id"].split()) for item in items if isinstance(item.get(":id"), str))
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            if ids[clean(item.get(":id"))] != 1:
                raise ValueError("Repeated portal row")
            if any(item.get(k) is None and counts[k] == size for k in FIELDS):
                raise ValueError("Missing field expected on every listing")
            rows.append(listing(item, updated))
        except (ValueError, OverflowError) as exc:
            name = item.get("village_name")
            label = " " + " ".join(name.split()) if isinstance(name, str) else ""
            skipped.append(f"row {pos}{label}: {exc}")
    # Discrepancies must be explainable by withheld records alone.
    for field, count in counts.items():
        key = "street" if field == "address" else field
        present = sum(r[key] is not None for r in rows)
        # A skipped row can account for a missing value, but cannot erase
        # a non-null field actually supplied in the directory.
        supplied = sum(item.get(field) is not None for item in items)
        if not supplied <= count <= present + len(skipped):
            raise ValueError("Field counts disagree with directory")
    return rows, skipped


def lookup(args, meta):
    term = name_key(args.name) if args.name else plain(args.suburb or args.operator)
    if not term:
        raise InputError("Supply a suburb, village name fragment or operator fragment")
    updated, size, counts = metadata(fetch(VIEW), datetime.now(timezone.utc))
    if datetime.now(timezone.utc) - updated > timedelta(days=30):
        meta["notice"] = "Snapshot over 30 days old. " + meta["notice"]
    meta["latest_data"] = updated.isoformat().replace("+00:00", "Z")
    time.sleep(1)
    rows, skipped = parse(fetch(URL), updated, size, counts)
    matches = [r for r in rows if (args.suburb and term == plain(r["suburb"]))
               or (args.name and term in name_key(r["village_name"]))
               or (args.operator and term in plain(r["operator"]))]
    missing = size - counts["operator"]
    meta.update(retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                directory_total=size, matched=len(matches), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                missing_operators=missing)
    if skipped:
        meta["notice"] += f" Skipped {len(skipped)} listings: " + " | ".join(skipped)
        if not matches:
            raise ValueError("Cannot confirm a match. " + meta["notice"])
    if not size:
        meta["notice"] = "No villages listed. Availability unknown. " + meta["notice"]
    elif not matches:
        raise InputError(f"No matching listing. Operator absent on {missing} of {len(rows)} rows.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--suburb", help="exact suburb")
    group.add_argument("--name", help="part of the village name")
    group.add_argument("--operator", help="part of the listed operator name")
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
        payload = error_envelope(6, f"Cannot verify directory snapshot: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {LICENCE}\n{URL}\nSnapshot {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['directory_total']} entries · {meta['missing_operators']} "
              f"operators missing across the directory. {meta['notice']}")
        for r in payload["results"]:
            print(" · ".join(r[k] or "unknown" for k in ("village_name", "street", "suburb", "phone_number",
                                                        "website", "operator")))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
