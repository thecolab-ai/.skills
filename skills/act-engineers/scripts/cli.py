#!/usr/bin/env python3
"""Look up entries on the ACT Engineers Public Register."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
DATASET = "piuu-cqvu"
VIEW = f"https://{HOST}/api/views/{DATASET}"
URL = f"https://{HOST}/resource/{DATASET}.json?$limit=5001&$order=identifier"
FIELDS = ("identifier", "name", "periodstart", "periodend", "license_class", "license_condition",
          "status", "verification_status")
ZONE = "Australia/Sydney"
CREDIT = "© Australian Capital Territory, Access Canberra. CC BY 4.0. Filtered and reformatted."
NOTICE = ("Snapshot of the active register. Automatic Mutual Recognition excluded. "
          "Missing conditions are unknown. No determination of eligibility or permitted work.")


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


def folded(value):
    return plain(value)


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=3000000, same_page=True))


def record(item, ids, today):
    row = {key: item.get(key) for key in FIELDS}
    for key, value in row.items():
        if key == "license_condition" and (value is None or value == ""):
            row[key] = None
        elif not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"unreadable {key}")
    identifier = row["identifier"]
    if not re.fullmatch("[0-9]{11}", identifier) or ids[identifier] != 1:
        raise ValueError("invalid or duplicate identifier")
    if not all(c.strip() for c in row["license_class"].split(";")):
        raise ValueError("incomplete engineering class")
    for field in ("periodstart", "periodend"):
        stamp = datetime.strptime(row[field], "%Y-%m-%dT00:00:00.000")
        row[field] = stamp.date().isoformat()
    if not row["periodstart"] <= today.isoformat() <= row["periodend"] or row["status"] != "Active":
        raise ValueError("dates or status inconsistent with active register")
    return row


def parse(view, data, now):
    if view["id"] != DATASET or view["attribution"] != "Access Canberra":
        raise ValueError("Unexpected register")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated > now:
        raise ValueError("Future register update")
    stats = {c["fieldName"]: c["cachedContents"] for c in view["columns"]}
    if not isinstance(data, list) or len(data) > 5000 or any(
            not re.fullmatch("[0-9]+", stats[k][field]) for k in FIELDS for field in ("null", "non_null")):
        raise ValueError("Invalid register or column count")
    if any(int(stats[k]["non_null"]) + int(stats[k]["null"]) != len(data) for k in FIELDS):
        raise ValueError("Incomplete, empty or oversized register")
    # The portal has been recorded answering a populated register with no rows and zero counts.
    if not data:
        raise ValueError("The portal returned an empty register, which cannot be confirmed")
    ids = Counter(r["identifier"] for r in data if isinstance(r, dict) and isinstance(r.get("identifier"), str))
    rows, skipped = [], []
    today = now.astimezone(ZoneInfo(ZONE)).date()
    for pos, item in enumerate(data, 1):
        try:
            rows.append(record(item, ids, today))
        except (ValueError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable registrations")
    return rows, skipped, updated


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--number", help="exact 11-digit register identifier")
    parser.add_argument("--name", help="part of published name")
    parser.add_argument("--class", dest="discipline", help="one full engineering class, e.g. Civil")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Access Canberra", licence=CREDIT)
    meta.update(metadata_url=VIEW, timezone=ZONE, notice=NOTICE)
    try:
        args = parser.parse_args(argv)
        if all(v is None for v in (args.name, args.discipline, args.number)):
            raise Invalid("Choose --name, --number or --class")
        if args.number is not None and not re.fullmatch("[0-9]{11}", args.number):
            raise Invalid("Supply the full 11-digit registration identifier")
        if any(v is not None and not folded(v) for v in (args.name, args.discipline)):
            raise Invalid("Empty name or class")
        view = fetch(VIEW)
        time.sleep(1)
        data = fetch(URL)
        now = now or datetime.now(timezone.utc)
        rows, skipped, updated = parse(view, data, now)
        found = [r for r in rows if (not args.number or r["identifier"] == args.number)
                 and (not args.name or folded(args.name) in folded(r["name"]))
                 and (not args.discipline or folded(args.discipline) in
                      {folded(c) for c in r["license_class"].split(";")})]
        if now - updated > timedelta(hours=72):
            meta["notice"] = "Snapshot over 72 hours old. " + NOTICE
        meta.update(latest_data=updated.isoformat().replace("+00:00", "Z"),
                    retrieved_at=now.isoformat().replace("+00:00", "Z"), total=len(data),
                    returned=len(found), paging_complete=True, partial=bool(skipped),
                    skipped=skipped, skipped_count=len(skipped))
        if not found:
            if skipped:
                raise ValueError("No verified match in partial register. Check skipped positions.")
            raise Invalid("No matching entry in this ACT snapshot. Registration elsewhere is unknown.")
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {ZONE} time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify register: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], NOTICE, file=sys.stderr)
    else:
        print(CREDIT, URL, m["notice"], sep="\n")
        print(f"{m['returned']} of {m['total']} | updated {m['latest_data']} | retrieved {m['retrieved_at']}")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["name"], r["identifier"], r["license_class"], sep=" | ")
            print(r["status"], "| verification", r["verification_status"], "|", r["periodstart"], "to", r["periodend"], ZONE)
            print("Conditions", r["license_condition"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
