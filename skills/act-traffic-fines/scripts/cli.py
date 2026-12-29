#!/usr/bin/env python3
"""Read ACT Government traffic and camera infringements for one calendar day or month."""
import html
import unicodedata
import argparse
from calendar import monthrange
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
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}/resource/vr9h-djj8.json"
KEYS = "infringement_type,offence_description"
STATS = ("count(*) as records,sum(infringement_count) as infringements,count(infringement_count) as counted,"
         "count(sum_of_penalty_amount) as priced,sum(sum_of_penalty_amount) as amount,"
         "min(offence_date) as first_day,max(offence_date) as last_day")
NOTE = ("ACT recorded infringements. Penalty amounts in AUD, payments unknown. "
        "One source row can cover several infringements. Blank amounts are unknown. "
        "Camera codes may require cleaning. TRF_TIN has no linkable camera codes.")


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


def period(text):
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}", text):
            start = date.fromisoformat(text + "-01")
            return start, start.replace(day=monthrange(start.year, start.month)[1])
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            day = date.fromisoformat(text)
            return day, day
    except ValueError:
        pass
    raise Invalid("Use YYYY-MM or YYYY-MM-DD")


def endpoint(where=None, grouped=False):
    params = {"$select": STATS}
    if where:
        params["$where"] = where
    if grouped:
        params.update({"$select": KEYS + "," + STATS, "$group": KEYS, "$order": KEYS, "$limit": 1001})
    return BASE + "?" + urlencode(params)


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=20, max_bytes=2_000_000, same_page=True))


def day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00\.000", value):
        raise ValueError("Unexpected offence date")
    return date.fromisoformat(value[:10])


def number(value):
    if not re.fullmatch(r"[0-9]{1,14}", value):
        raise ValueError("Expected whole numbers")
    return int(value)


def stats(row, start, end):
    first, last = day(row["first_day"]), day(row["last_day"])
    records, count, priced = (number(row[k]) for k in ("records", "infringements", "priced"))
    if (not start <= first <= last <= end or not 1 <= records <= count or priced > records
            or row["counted"] != row["records"] or bool(priced) != (row.get("amount") is not None)):
        raise ValueError("Inconsistent totals or offence dates")
    amount = number(row["amount"]) if priced else None
    return dict(first_day=str(first), last_day=str(last), source_rows=records, infringements=count,
                missing_amount_rows=records - priced, known_penalty_aud=amount,
                total_penalty_aud=amount if records == priced else None)


def totals(rows):
    amounts = [r["known_penalty_aud"] for r in rows if r["known_penalty_aud"] is not None]
    known = sum(amounts) if amounts else None
    missing = sum(r["missing_amount_rows"] for r in rows)
    return dict(first_day=min((r["first_day"] for r in rows), default=None),
                last_day=max((r["last_day"] for r in rows), default=None),
                source_rows=sum(r["source_rows"] for r in rows), infringements=sum(r["infringements"] for r in rows),
                missing_amount_rows=missing, known_penalty_aud=known, total_penalty_aud=None if missing else known)


def groups(rows, summary, start, end):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000:
        raise ValueError("Empty or oversized breakdown")
    expected = stats(summary, start, end)
    parsed, skipped = [], []
    for pos, row in enumerate(rows, 1):
        try:
            kind, label = row["infringement_type"], row["offence_description"]
            if not all(isinstance(s, str) and s.strip() and "\ufffd" not in s for s in (kind, label)):
                raise ValueError("Unreadable offence or type")
            parsed.append((pos, kind, label, stats(row, start, end)))
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(dict(group=pos, reason=str(exc)))
    counts = Counter((kind, label) for _, kind, label, _ in parsed)
    results = []
    for pos, kind, label, values in parsed:
        if counts[kind, label] > 1:
            skipped.append(dict(group=pos, reason="Repeated type and offence"))
        else:
            results.append(dict(infringement_type=kind.strip(), offence=label.strip(), **values))
    if not results or (not skipped and totals(results) != expected):
        raise ValueError("Breakdown missing or inconsistent with source totals")
    return results, skipped


def code(text):
    if not re.fullmatch("[a-zA-Z0-9-]{1,20}", text.strip()):
        raise argparse.ArgumentTypeError("Supply a code with letters, digits or hyphens")
    return text.strip().upper()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("period", help="ACT offence month YYYY-MM or day YYYY-MM-DD")
    parser.add_argument("--camera", type=code, help="exact camera location code")
    parser.add_argument("--state", type=code, help="registration state code")
    parser.add_argument("--match", help="part of offence description or infringement type")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE, "ACT Government", licence="© Australian Capital Territory, CC BY 4.0. Grouped and reformatted.")
    try:
        args = parser.parse_args(argv)
        start, end = period(args.period)
        term = plain(args.match)
        if args.match is not None and not term:
            raise Invalid("Supply non-blank search text")
        clause = f"offence_date between '{start}' and '{end}'"
        for field, value in (("camera_location", args.camera), ("registration_state", args.state)):
            if value:
                clause += f" AND {field}='{value}'"
        url = endpoint(clause, True)
        meta.update(source_url=url, coverage_url=endpoint(), totals_url=endpoint(clause), period=args.period,
                    timezone="Australia/Sydney", camera=args.camera, state=args.state, match=args.match)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        coverage, = fetch(meta["coverage_url"])
        zero = {"records": "0", "priced": "0", "counted": "0"}
        if coverage == zero:
            time.sleep(1)
            summary = fetch(meta["totals_url"])
            time.sleep(1)
            if summary != [zero] or fetch(url) != []:
                raise ValueError("Zero source coverage disagrees with selected records")
            meta.update(latest_data=None, retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        total=0, returned=0, paging_complete=True, partial=False, skipped=[], skipped_count=0,
                        warnings=[], matched_totals=totals([]),
                        note=NOTE + " The source lists no records at all. Infringements are unknown.")
            return result_envelope([], meta)
        earliest, latest = day(coverage["first_day"]), day(coverage["last_day"])
        if not earliest <= latest <= today:
            raise ValueError("Invalid source coverage")
        if start > latest or end < earliest:
            raise Invalid(f"Published offence dates run from {earliest} to {latest}")
        time.sleep(1)
        summary, = fetch(meta["totals_url"])
        empty = summary == zero
        time.sleep(1)
        rows = fetch(url)
        if empty and rows != []:
            raise ValueError("Zero source totals disagree with grouped records")
        records, skipped = ([], []) if empty else groups(rows, summary, max(start, earliest), min(end, latest))
        found = [r for r in records if term in plain(r["offence"]) or term in plain(r["infringement_type"])]
        warnings = []
        if start < earliest or end > latest:
            warnings.append(f"Requested period extends outside published offence dates {earliest} to {latest}")
        if today - latest > timedelta(days=45):
            warnings.append("Latest published offence date over 45 days old")
        if skipped:
            warnings.append("Totals cover verified groups only")
        if any(r["missing_amount_rows"] for r in found):
            warnings.append("Some penalties unknown. Known subtotal covers only rows with amounts.")
        meta.update(latest_data=str(latest), retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    total=len(rows), returned=len(found), paging_complete=not skipped, partial=bool(warnings),
                    skipped=skipped, skipped_count=len(skipped), warnings=warnings, note=NOTE)
        if not found and skipped:
            raise ValueError("No verifiable match in partial breakdown")
        if not found and not empty:
            raise Invalid("No matching offence or infringement type")
        if empty:
            meta["note"] += " The source lists no records for this selection. Coverage may be incomplete."
        meta["matched_totals"] = totals(found)
        if skipped or end > latest or start < earliest:
            meta["matched_totals"]["total_penalty_aud"] = None
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify traffic infringements: {exc}", meta)


def describe(row):
    amount = row["known_penalty_aud"]
    return (f"{row['infringements']} infringements | known AUD {amount if amount is not None else 'unknown'} "
            f"| {row['missing_amount_rows']} of {row['source_rows']} source rows unpriced")


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "latest offence", m["latest_data"] or "unknown", "retrieved", m["retrieved_at"])
        print(m["period"], "camera", m["camera"] or "all", "registration", m["state"] or "all", m["note"])
        if m["partial"]:
            print("Partial.", *m["warnings"], "Skipped", m["skipped"])
        print(f"{m['returned']}/{m['total']} groups", describe(m["matched_totals"]))
        for row in data["results"]:
            print(row["infringement_type"], row["offence"], describe(row), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
