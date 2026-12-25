#!/usr/bin/env python3
"""Search the ACT list of pest and weed control operators."""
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

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
DATASET = "gg97-ghvs"
FIELDS = ("business_name", "operation", "auth_number", "jurisdiction")
BASE = f"https://{HOST}/resource/{DATASET}.json"
COUNT = BASE + "?$select=count(*),max(:updated_at)"
URL = BASE + f"?$select={','.join(FIELDS)},:updated_at&$limit=1001&$order=auth_number"
CREDIT = "© Australian Capital Territory. CC BY 4.0. Filtered and reformatted."
NOTICE = ("Environmental authorisation numbers, distinct from licence numbers. "
          "Current validity, expiry, conditions and permitted products unknown. "
          "Operation wording varies. A search may miss spelling variants.")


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


def record(item, ids, updated):
    row = {}
    for key in FIELDS:
        value = item[key]
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"unreadable {key}")
        row[key] = value.strip()
    number = row["auth_number"]
    if not re.fullmatch("[0-9]+", number) or ids[number] != 1:
        raise ValueError("invalid or duplicate authorisation number")
    if row["jurisdiction"] != "ACT":
        raise ValueError("unexpected jurisdiction")
    stamp = datetime.fromisoformat(item[":updated_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > updated:
        raise ValueError("inconsistent row time")
    return row


def parse(summary, data, now):
    info, = summary
    if not isinstance(data, list) or len(data) > 1000 or info["count"] != str(len(data)):
        raise ValueError("Incomplete, empty or oversized operator list")
    stamp = info.get("max_updated_at")
    if not data and stamp is None:
        return [], [], None
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if (updated.tzinfo is None or updated > now
            or data and not any(isinstance(r, dict) and r.get(":updated_at") == stamp for r in data)):
        raise ValueError("Future or inconsistent update")
    ids = Counter(r["auth_number"].strip() for r in data
                  if isinstance(r, dict) and isinstance(r.get("auth_number"), str))
    rows, skipped = [], []
    for pos, item in enumerate(data, 1):
        try:
            rows.append(record(item, ids, updated))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, reason=str(exc)))
    if data and not rows:
        raise ValueError("No verifiable operators")
    return rows, skipped, updated


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--number", help="exact environmental authorisation number")
    parser.add_argument("--business", help="part of published business name")
    parser.add_argument("--operation", help="part of operation as printed, e.g. weed")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence=CREDIT)
    meta.update(count_url=COUNT, notice=NOTICE)
    try:
        args = parser.parse_args(argv)
        if args.number is not None and not re.fullmatch("[0-9]+", args.number):
            raise Invalid("Supply the digits of the environmental authorisation number")
        if any(v is not None and not folded(v) for v in (args.business, args.operation)):
            raise Invalid("Empty business name or operation")
        summary = fetch(COUNT)
        time.sleep(1)
        data = fetch(URL)
        now = now or datetime.now(timezone.utc)
        rows, skipped, updated = parse(summary, data, now)
        found = [r for r in rows if (not args.number or r["auth_number"] == args.number)
                 and (not args.business or folded(args.business) in folded(r["business_name"]))
                 and (not args.operation or folded(args.operation) in folded(r["operation"]))]
        if updated is not None and now - updated > timedelta(hours=72):
            meta["notice"] = "Snapshot over 72 hours old. " + NOTICE
        meta.update(latest_data=updated.isoformat().replace("+00:00", "Z") if updated else None,
                    retrieved_at=now.isoformat().replace("+00:00", "Z"), total=len(data),
                    returned=len(found), paging_complete=True, partial=bool(skipped),
                    skipped=skipped, skipped_count=len(skipped))
        if not rows:
            meta["notice"] += " No operators listed. Current authorisation is unknown."
        elif not found:
            if skipped:
                raise ValueError("No verified match in partial list. Check skipped positions.")
            raise Invalid("No matching entry in this ACT snapshot. Coverage is limited to printed labels.")
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify operator list: {exc}", meta)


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
            print(r["auth_number"], r["business_name"], r["operation"], r["jurisdiction"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
