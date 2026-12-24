#!/usr/bin/env python3
"""Look up published ACT vehicle groups by garaging suburb, make, model and emissions label."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}/resource/h4vn-y97q.json?"
SUMMARY = BASE + urlencode({"$select": "count(*) as records,min(data_as_at) as first_day,max(data_as_at) as last_day"})
URL = BASE + urlencode({"$limit": 20001, "$order": ":id"})
FIELDS = ("suburb", "make", "model", "emissions_category")
TZ = "Australia/Sydney"
NOTE = ("Published groups only. Counts of 10 or fewer suppressed. Complete vehicle totals unknown. "
        "Garaging suburb, includes trailers and motorbikes. Emissions categories apply only to light "
        "vehicles since emission recording began. Labels can contain errors.")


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


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=20, max_bytes=4_000_000, same_page=True)


def label(value, field):
    if field in ("emissions_category", "model") and (value is None or value == ""):
        return None
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Invalid {field}")
    return value.strip()


def parse(summary, rows, today):
    if not isinstance(rows, list) or len(rows) > 20000 or summary["records"] != str(len(rows)):
        raise ValueError("Malformed, oversized or truncated snapshot")
    stamp = summary.get("last_day")
    if not rows:
        if stamp is not None or summary.get("first_day") is not None:
            raise ValueError("Empty snapshot has a date")
        return None, [], []
    if stamp != summary["first_day"] or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00\.000", stamp):
        raise ValueError("Expected one ACT snapshot date")
    snapshot = date.fromisoformat(stamp[:10])
    if snapshot > today:
        raise ValueError("Future snapshot")
    for field in FIELDS:
        if not any(isinstance(row, dict) and field in row for row in rows):
            raise ValueError(f"Missing column {field}")
    parsed, skipped = [], []
    for pos, row in enumerate(rows, 1):
        try:
            if row["data_as_at"] != stamp:
                raise ValueError("Unknown snapshot date")
            record = {field: label(row.get(field), field) for field in FIELDS}
            if not re.fullmatch("[0-9]{1,9}", row["count"]) or int(row["count"]) <= 10:
                raise ValueError("Invalid or suppressed count")
            record["count"] = int(row["count"])
            key = tuple((record[k] or "").casefold() for k in FIELDS)
            parsed.append((pos, key, record))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, reason=str(exc)))
    occurrences = Counter(key for _, key, _ in parsed)
    result = []
    for pos, key, record in parsed:
        if occurrences[key] != 1:
            skipped.append(dict(position=pos, reason="Repeated group"))
        else:
            result.append(record)
    if not result:
        raise ValueError("No verifiable groups")
    return snapshot, result, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    for field in FIELDS:
        parser.add_argument("--" + field.replace("_", "-"), help="Exact published label, case insensitive")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence="© Australian Capital Territory, CC BY 4.0. Filtered and reformatted.")
    try:
        args = parser.parse_args(argv)
        filters = {k: getattr(args, k).strip() for k in FIELDS if getattr(args, k) is not None}
        if not all(map(plain, filters.values())):
            raise Invalid("Use non-blank filter values")
        summary, = fetch(SUMMARY)
        time.sleep(1)
        rows = fetch(URL)
        now = datetime.now(ZoneInfo(TZ))
        snapshot, records, skipped = parse(summary, rows, now.date())
        found = [r for r in records if all(plain(r[k]) == plain(v) for k, v in filters.items())]
        stale = snapshot is not None and now.date() - snapshot > timedelta(days=62)
        meta.update(summary_url=SUMMARY, latest_data=snapshot.isoformat() if snapshot else None, timezone=TZ,
                    retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    filters=filters, total=len(rows), returned=len(found), paging_complete=True,
                    partial=True, skipped_count=len(skipped), skipped=skipped, stale=stale,
                    note=("Snapshot over 62 days old. " if stale else "") + NOTE)
        if not found and skipped:
            raise ValueError("No verified match in damaged table")
        if rows and not found:
            raise Invalid("No matching published group. Counts of 10 or fewer are suppressed. Actual count unknown.")
        if not rows:
            meta["note"] += " No groups listed. Actual vehicle counts unknown."
        meta["published_subtotal"] = sum(row["count"] for row in found) if rows else None
        return result_envelope(sorted(found, key=lambda row: -row["count"]), meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {TZ} time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify vehicle snapshot: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["latest_data"], TZ, "| retrieved", m["retrieved_at"], "|", m["licence"], URL)
        print("Partial.", m["note"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], m["skipped"])
        print(f"{m['returned']}/{m['total']} groups | published subtotal {m['published_subtotal']} vehicles")
        for r in data["results"]:
            print(r["suburb"], r["make"], r["model"] or "model unknown",
                  r["emissions_category"] or "category unknown", r["count"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
