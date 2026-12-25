#!/usr/bin/env python3
"""Read ACT building and pest inspections or the separate inspector directory."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = "https://" + HOST
JOBS = "m74i-tmcb"
PEOPLE = "6a8v-5m2k"
FIELDS = {
    JOBS: ("suburb", "address", "date_of_inspection", "date_prepared", "inspection_type", "inspector"),
    PEOPLE: ("inspector_number", "company_name", "first_name", "last_name"),
}
OWNER = "Access Canberra"
RIGHTS = "ACT Government. No dataset-specific licence stated."
NOTE = ("Published entries only. Dates are Canberra calendar dates. Missing fields are unknown. "
        "Spelling varies and entries can repeat. No report contents, licence or compliance determination.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fold(s):
    return plain(s)


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=3_000_000, same_page=True))


def metadata(view, dataset, now):
    if view["attribution"] != OWNER or view["id"] != dataset:
        raise ValueError("Unexpected register")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated - now > timedelta(minutes=5):
        raise ValueError("Future snapshot update")
    cols = {c["fieldName"]: c["cachedContents"] for c in view["columns"]}
    sizes = {k: int(cols[k]["non_null"]) for k in FIELDS[dataset]}
    total, = {sizes[k] + int(cols[k]["null"]) for k in sizes}
    count = sizes[FIELDS[dataset][0]]
    if total and (not 0 < count <= total or any(v > count or v < 1 for v in sizes.values())) or not total and any(sizes.values()):
        raise ValueError("Inconsistent source counts")
    if dataset == PEOPLE and (count != total or sizes["company_name"] != count):
        raise ValueError("Missing number or company")
    return updated, total, sizes


def suburb_query(groups, term, total, sizes):
    # Use exact labels from the grouped response, including leading and trailing spaces.
    if not isinstance(groups, list) or not 1 <= len(groups) <= 1000:
        raise ValueError("Missing or oversized suburb index")
    labels = {}
    for g in groups:
        name, n = g.get("suburb"), int(g["n"])
        if name in labels or n < 1 or (name is not None and not fold(name)):
            raise ValueError("Invalid suburb index")
        labels[name] = n
    if sum(labels.values()) != total or total - labels.get(None, 0) != sizes["suburb"]:
        raise ValueError("Incomplete suburb index")
    selected = [k for k in labels if fold(k) == plain(term)]
    if not selected:
        raise Invalid("No matching suburb label. Verify the register spelling.")
    names = ",".join("'" + k.replace("'", "''") + "'" for k in selected)
    return "suburb in (" + names + ")", sum(labels[k] for k in selected)


def parse(data, dataset, expected, updated, sizes, suburb=None):
    if not isinstance(data, list) or len(data) != expected:
        raise ValueError("Register rows disagree with count")
    ids, results = set(), []
    for item in data:
        identity = item[":id"]
        stamp = datetime.fromisoformat(item[":updated_at"].replace("Z", "+00:00"))
        if not isinstance(identity, str) or not identity.strip() or identity in ids:
            raise ValueError("Missing or repeated source row ID")
        ids.add(identity)
        if stamp.tzinfo is None or stamp >= updated + timedelta(seconds=1):
            raise ValueError("Source row newer than metadata")
        row = {k: item.get(k) for k in FIELDS[dataset]}
        for k, v in row.items():
            if k in ("first_name", "last_name") and (v is None or isinstance(v, str) and not fold(v)):
                row[k] = None
                continue
            if not isinstance(v, str) or not fold(v) or "\ufffd" in v:
                raise ValueError("Missing or invalid " + k)
        if dataset == JOBS:
            if fold(row["suburb"]) != suburb:
                raise ValueError("Suburb filter ignored")
            for key in ("date_of_inspection", "date_prepared"):
                row[key] = datetime.strptime(row[key], "%Y-%m-%dT00:00:00.000").date().isoformat()
            row["prepared_before_inspection"] = row["date_prepared"] < row["date_of_inspection"]
        elif not re.fullmatch("[0-9]+", row["inspector_number"]):
            raise ValueError("Invalid inspector number")
        results.append(row)
    if dataset == PEOPLE:
        for key in sizes:
            if sum(r.get(key) is not None for r in data) != sizes[key]:
                raise ValueError("Unexpected count for " + key)
    return results


def lookup(args, meta):
    dataset = JOBS if args.suburb is not None else PEOPLE
    meta.update(source_url=f"{BASE}/d/{dataset}", metadata_url=f"{BASE}/api/views/{dataset}.json")
    if args.address is not None and dataset != JOBS:
        raise Invalid("--address requires --suburb")
    if any(v is not None and not fold(v) for v in (args.company, args.number, args.address, args.suburb)):
        raise Invalid("Empty filter")
    if args.number and not re.fullmatch("[0-9]+", args.number):
        raise Invalid("Enter digits for inspector number")
    view = fetch(meta["metadata_url"])
    updated, total, sizes = metadata(view, dataset, datetime.now(timezone.utc))
    if datetime.now(timezone.utc) - updated > timedelta(days=45):
        meta["notice"] = "Snapshot over 45 days old. " + meta["notice"]
    meta.update(latest_data=updated.isoformat().replace("+00:00", "Z"), register_rows=total)
    base = f"{BASE}/resource/{dataset}.json?"
    query = {"$select": ",".join((*FIELDS[dataset], ":id", ":updated_at")), "$limit": 5001}
    expected = total
    if dataset == JOBS and total:
        index = {"$select": "suburb,count(*) as n", "$group": "suburb", "$limit": 1001}
        time.sleep(1)
        groups = fetch(base + urlencode(index))
        query["$where"], expected = suburb_query(groups, fold(args.suburb), total, sizes)
        query["$order"] = "date_of_inspection desc,:id"
        meta.update(suburb_rows=expected, rows_without_suburb=total - sizes["suburb"])
    if expected > 5000:
        raise ValueError("More than 5000 source rows for this lookup")
    meta["data_url"] = base + urlencode(query)
    time.sleep(1)
    rows = parse(fetch(meta["data_url"]), dataset, expected, updated, sizes, fold(args.suburb))
    if args.company:
        rows = [r for r in rows if fold(args.company) in fold(r["company_name"])]
    if args.number:
        rows = [r for r in rows if args.number == r["inspector_number"]]
    if args.address:
        rows = [r for r in rows if fold(args.address) in fold(r["address"])]
    if not total:
        meta["notice"] += " No entries listed. Current inspection or registration status is unknown."
    elif not rows:
        raise Invalid("No matching entry in this snapshot. Check spelling and abbreviations.")
    meta.update(retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                returned=len(rows), paging_complete=True)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--suburb", help="exact suburb in the inspections register")
    group.add_argument("--company", help="company name fragment in the inspector directory")
    group.add_argument("--number", help="exact inspector number in the directory")
    parser.add_argument("--address", help="address fragment within a suburb")
    parser.add_argument("--json", action="store_true")
    meta = provenance(f"{BASE}/d/{JOBS}", OWNER, licence=RIGHTS)
    meta.update(notice=NOTE)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except Invalid as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        payload = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                 f"Network failure: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        payload = error_envelope(6, f"Cannot verify register: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, RIGHTS, meta["source_url"])
        print("Snapshot {latest_data} · retrieved {retrieved_at} · {returned} matches · "
              "{register_rows} register rows".format(**meta))
        if "suburb_rows" in meta:
            print("{suburb_rows} suburb entries · {rows_without_suburb} rows without suburb excluded".format(**meta))
        print(meta["notice"])
        for row in payload["results"]:
            print(" | ".join(f"{k} = {v if v is not None else 'unknown'}" for k, v in row.items()))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
