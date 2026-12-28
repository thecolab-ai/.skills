#!/usr/bin/env python3
"""Find rows in the ACT open-data snapshot of the contaminated sites register."""
import html
import re
import unicodedata
import argparse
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
DATASET = "ecgf-jdca"
URL = f"https://{HOST}/resource/{DATASET}.json?$select=*,%3Aid,%3Aupdated_at&$limit=1001"
VIEW = f"https://{HOST}/api/views/{DATASET}.json"
LICENCE = "© ACT Government, CC BY 4.0. Filtered and reformatted."
NOTICE = ("Dated snapshot of audit register only. May be out of date and excludes other sites. "
          "Contamination and safety unknown regardless of matches. Location fields may be incomplete "
          "or inconsistent. 'Current' refers to the published snapshot. Some IDs are missing.")
PLACES = ("district_notified", "division_notified", "district_current", "division_current")
REQUIRED = ("district_notified", "division_notified", "section_notified", "block_notified")
FIELDS = ("id", *REQUIRED, "district_current", "division_current", "section_current",
          "block_current", "notified_under_section", "site_description")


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
    size = counts["district_notified"]
    if (not 0 < size <= 1000
            or any(counts[key] != size for key in REQUIRED)
            or any(not 0 <= count <= size
                   or ("null" in columns[key] and count + int(columns[key]["null"]) != size)
                   for key, count in counts.items())):
        raise ValueError("Missing or unexpected row count")
    return updated, counts


def parse(data, updated, counts):
    if not isinstance(data, list) or len(data) != counts["district_notified"]:
        raise ValueError("Incomplete register")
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
        rows.append(row)
    if any(sum(row[key] is not None for row in rows) != count for key, count in counts.items()):
        raise ValueError("Field counts disagree with register")
    return rows


def lookup(args, meta):
    term = plain(args.place) if args.place is not None else args.id.strip().casefold()
    if not term or term == "-":
        raise InputError("Supply a place name or site ID")
    updated, counts = metadata(fetch(VIEW), datetime.now(timezone.utc))
    if datetime.now(timezone.utc) - updated > timedelta(days=366):
        meta["notice"] = "Snapshot over 366 days old. " + meta["notice"]
    meta["latest_data"] = updated.isoformat().replace("+00:00", "Z")
    time.sleep(1)
    rows = parse(fetch(URL), updated, counts)
    meta.update(retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                register_total=len(rows), paging_complete=True)
    keys = PLACES if args.place else ("id",)
    matches = []
    for row in rows:
        fields = [k for k in keys if (plain(row[k]) if args.place else (row[k] or "").strip().casefold()) == term]
        if fields:
            matches.append(dict(row, matched_fields=fields))
    meta["matched"] = len(matches)
    if not matches:
        raise InputError("No matching name or ID in this snapshot. Contamination and safety unknown.")
    return result_envelope(matches, meta)


def location(row, suffix):
    return " / ".join(row[k + "_" + suffix] or "?" for k in ("district", "division", "section", "block"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--place", help="exact district or division name, notified or current")
    group.add_argument("--id", help="exact register ID")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence=LICENCE)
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
        print("Locations show district / division / section / block. Missing fields use ?")
        for row in payload["results"]:
            print(f"ID {row['id'] or '?'} · {row['site_description'] or '?'} · "
                  f"notified under {row['notified_under_section'] or '?'}")
            print(f"  Notified {location(row, 'notified')} · current {location(row, 'current')}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
