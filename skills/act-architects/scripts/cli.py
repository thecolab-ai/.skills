#!/usr/bin/env python3
"""Search the ACT register of architects."""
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
DATASET = "5gye-c7hr"
VIEW = f"https://{HOST}/api/views/{DATASET}"
FIELDS = ("surname", "given_names", "registration_number", "expiry_date", "business_location")
URL = f"https://{HOST}/resource/{DATASET}.json?$select={','.join(FIELDS)}&$limit=2001&$order=registration_number"
COUNT = f"https://{HOST}/resource/{DATASET}.json?$select=count(*)"
ZONE = "Australia/Sydney"
CREDIT = "© Australian Capital Territory, Access Canberra. CC BY 4.0. Filtered and reformatted."
NOTICE = ("Daily register snapshot. Eligibility and present status unknown. "
          "Business locations may be missing or incomplete. No firm accreditation.")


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
    row = {}
    for key in FIELDS:
        value = item.get(key)
        if key == "business_location" and (value is None or value == ""):
            row[key] = None
        elif not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"unreadable {key}")
        else:
            row[key] = value.strip()
    number = row["registration_number"]
    if not re.fullmatch("[0-9]+", number) or ids[number] != 1:
        raise ValueError("invalid or duplicate registration number")
    expiry = datetime.strptime(row["expiry_date"], "%d %B %Y").date()
    row.update(expiry_iso=expiry.isoformat(), past_expiry=expiry < today)
    return row


def parse(view, data, count, now):
    if view["id"] != DATASET or view["attribution"] != "Access Canberra":
        raise ValueError("Unexpected register")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if updated > now:
        raise ValueError("Future register update")
    if not set(FIELDS) <= {c["fieldName"] for c in view["columns"]}:
        raise ValueError("Changed register columns")
    # The column totals in the metadata can lag the daily update, so ask for the current count.
    if not isinstance(data, list) or len(data) > 2000 or [int(c["count"]) for c in count] != [len(data)]:
        raise ValueError("Incomplete, empty or oversized register")
    ids = Counter(r["registration_number"].strip() for r in data if isinstance(r, dict) and isinstance(r.get("registration_number"), str))
    rows, skipped = [], []
    today = now.astimezone(ZoneInfo(ZONE)).date()
    for pos, item in enumerate(data, 1):
        try:
            rows.append(record(item, ids, today))
        except (ValueError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, reason=str(exc)))
    if data and not rows:
        raise ValueError("No verifiable registrations")
    return rows, skipped, updated


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--number", help="exact registration number")
    parser.add_argument("--name", help="part of given names followed by surname")
    parser.add_argument("--location", help="part of the published business location")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Access Canberra", licence=CREDIT)
    meta.update(metadata_url=VIEW, timezone=ZONE, notice=NOTICE)
    try:
        args = parser.parse_args(argv)
        if all(v is None for v in (args.name, args.location, args.number)):
            raise Invalid("Choose --name, --number or --location")
        if args.number is not None and not re.fullmatch("[0-9]+", args.number):
            raise Invalid("Use the registration number digits")
        if any(v is not None and not folded(v) for v in (args.name, args.location)):
            raise Invalid("Empty name or business location")
        view = fetch(VIEW)
        time.sleep(1)
        data = fetch(URL)
        time.sleep(1)
        count = fetch(COUNT)
        now = now or datetime.now(timezone.utc)
        rows, skipped, updated = parse(view, data, count, now)
        candidates = [r for r in rows if (not args.number or r["registration_number"] == args.number)
                      and (not args.name or folded(args.name) in folded(r["given_names"] + " " + r["surname"]))]
        missing = sum(r["business_location"] is None for r in candidates)
        found = [r for r in candidates if not args.location or
                 folded(args.location) in folded(r["business_location"] or "")]
        past = sum(r["past_expiry"] for r in found)
        partial = bool(skipped or past or (args.location and missing))
        if now - updated > timedelta(hours=48):
            meta["notice"] = "Snapshot over 48 hours old. " + NOTICE
        meta.update(latest_data=updated.isoformat().replace("+00:00", "Z"),
                    retrieved_at=now.isoformat().replace("+00:00", "Z"), total=len(data),
                    returned=len(found), paging_complete=True, partial=partial,
                    missing_locations=missing, past_expiries=past,
                    skipped=skipped, skipped_count=len(skipped))
        if not rows:
            meta["notice"] += " No registrations listed. Current registration is unknown."
        elif not found:
            if skipped:
                raise ValueError("No verified match in partial register. Check skipped positions.")
            raise Invalid(f"No match in searchable records. {missing} missing locations among name/number matches.")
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
        print("Missing locations before location filter", m["missing_locations"])
        if m["partial"]:
            print("Partial. Past expiries", m["past_expiries"], "| skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["registration_number"], r["given_names"] + " " + r["surname"],
                  r["business_location"] or "location unknown", sep=" | ")
            print("Expiry", r["expiry_iso"], ZONE, "| past expiry" if r["past_expiry"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
