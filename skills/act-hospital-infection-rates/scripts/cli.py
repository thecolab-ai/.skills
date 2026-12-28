#!/usr/bin/env python3
"""Read ACT public hospital infection rates or ACT-wide hand hygiene audit results."""
import argparse
import html
import unicodedata
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}/resource/namn-x5n9.json"
TOTAL = BASE + "?$select=count(*),max(:updated_at)"
URL = BASE + "?$select=*,:updated_at&$limit=1001"
DASHBOARD = "https://www.act.gov.au/open/act-health-service-data-dashboard/infection-prevention-and-control"
TZ = "Australia/Sydney"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
LOCATIONS = {"act": "ACT", "canberra": "Canberra Hospital", "north": "North Canberra Hospital",
             "university": "University of Canberra Hospital"}
MEASURES = {"infection": "Staphylococcus aureus bloodstream infection rate",
            "hygiene": "Estimated hand hygiene rate"}
UNITS = {"infection": "healthcare-associated infections per 10,000 patient days", "hygiene": "percent"}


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


def location_key(value):
    name = plain(value)
    for key, label in LOCATIONS.items():
        if name in (key, plain(label), plain(label.removesuffix(" Hospital"))):
            return key
    raise Invalid("Choose ACT, Canberra Hospital, North Canberra Hospital or University of Canberra Hospital")


def check_url(requested, final):
    expected, actual = urlsplit(requested), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname
            or unquote(actual.path).rstrip("/") != expected.path.rstrip("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
            sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the source or query")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                          accept="application/json,*/*", expect_json=True)
    check_url(url, final)
    return json.loads(body)


def stamp(text):
    if not text.endswith("Z"):
        raise ValueError("Expected UTC portal timestamp")
    return datetime.fromisoformat(text[:-1] + "+00:00")


def parse(total, rows, now):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000 or total["count"] != str(len(rows)):
        raise ValueError("Empty, oversized or truncated table")
    latest = total["max_updated_at"]
    updated = stamp(latest)
    if updated > now or not any(isinstance(r, dict) and r.get(":updated_at") == latest for r in rows):
        raise ValueError("Inconsistent portal update")
    reports = {m: {} for m in MEASURES}
    keys, parsed, skipped = [], [], []
    names = {name: key for key, name in MEASURES.items()}
    for index, row in enumerate(rows, 1):
        try:
            topic = names[row["measure"]]
            label, year = row["time_period"].split()
            if not re.fullmatch("[1-9][0-9]{3}", year):
                raise ValueError("Unknown year")
            period = datetime(int(year), MONTHS.index(label) + 1, 1).date()
            if period >= updated.astimezone(now.tzinfo).date().replace(day=1):
                raise ValueError("Unfinished reporting month")
            reports[topic].setdefault(period, {})
            location = row["location"]
            if location not in LOCATIONS.values() or (topic == "hygiene" and location != "ACT"):
                raise ValueError("Unknown location for this measure")
            key = topic, period, location
            keys.append(key)
            year_start = period.year if period.month >= 7 else period.year - 1
            if row["financial_year"] != f"{year_start}-{(year_start + 1) % 100:02d}":
                raise ValueError("Financial year mismatch")
            row_update = stamp(row[":updated_at"])
            if row_update > updated or period >= row_update.astimezone(now.tzinfo).date().replace(day=1):
                raise ValueError("Inconsistent row update")
            if row["unit_of_measure"] != ("Percentage" if topic == "hygiene" else "Number"):
                raise ValueError("Changed source units")
            raw = row["monthly_outcome"]
            if not re.fullmatch("[0-9]{1,6}(?:[.][0-9]{1,8})?", raw) or (topic == "hygiene" and float(raw) > 100):
                raise ValueError("Invalid reported rate")
            record = dict(location=location, measure=row["measure"], financial_year=row["financial_year"],
                          time_period=row["time_period"], monthly_outcome=float(raw),
                          unit_of_measure=row["unit_of_measure"], rate_unit=UNITS[topic])
            parsed.append((index, key, record))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            skipped.append(dict(row=index, reason=str(exc)))
    counts = Counter(keys)
    for index, key, record in parsed:
        topic, period, location = key
        if counts[key] > 1:
            skipped.append(dict(row=index, reason="Repeated measure, period and location"))
        else:
            reports[topic][period][location] = record
    for issue in skipped:
        source = rows[issue["row"] - 1]
        if isinstance(source, dict):
            for field in ("measure", "location", "time_period"):
                if isinstance(source.get(field), str):
                    issue[field] = source[field]
    return reports, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", type=plain, choices=MEASURES)
    parser.add_argument("--month", help="YYYY-MM, default latest published period for the chosen measure")
    parser.add_argument("--location", type=location_key, choices=LOCATIONS, help="hygiene covers ACT only")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence="Australian Capital Territory. No separate dataset licence stated.")
    try:
        args = parser.parse_args(argv)
        if args.month is not None:
            args.month = re.sub("[\u2010-\u2015\u2212]", "-", args.month.strip())
            if not re.fullmatch("[1-9][0-9]{3}-(?:0[1-9]|1[0-2])", args.month):
                raise Invalid("Use YYYY-MM")
        if args.topic == "hygiene" and args.location not in (None, "act"):
            raise Invalid("Hygiene is only reported across the ACT")
        total, = fetch(TOTAL)
        if not isinstance(total, dict) or set(total) - {"count", "max_updated_at"}:
            raise ValueError("Unexpected portal count response")
        time.sleep(1)
        rows = fetch(URL)
        now = datetime.now(ZoneInfo(TZ))
        if rows == [] and total.get("count") == "0" and total.get("max_updated_at") is None:
            if args.topic == "hygiene":
                meta["audit_months"] = []
            meta.update(topic=args.topic, dashboard=DASHBOARD, timezone=TZ, report_month=args.month,
                        latest_data=None, portal_update=None, stale=None, total=0, returned=0,
                        paging_complete=True, partial=False, skipped=[], skipped_count=0, missing_locations=[],
                        note="No rates listed. Infection and hygiene outcomes unknown.")
            return result_envelope([], meta)
        reports, skipped = parse(total, rows, now)
        meta.update(skipped=skipped, skipped_count=len(skipped))
        series = reports[args.topic]
        if not series:
            raise ValueError("Selected series missing")
        verified = sorted(date for date, records in series.items() if records)
        if args.topic == "hygiene":
            meta["audit_months"] = [f"{date:%Y-%m}" for date in verified]
        if not verified:
            raise ValueError("No verifiable reporting months")
        latest = verified[-1]
        # A damaged newest period must fail a default lookup, never silently fall back.
        period = datetime.strptime(args.month, "%Y-%m").date() if args.month else max(series)
        if period not in series:
            if skipped:
                raise ValueError("No verifiable period in damaged table")
            message = f"No published {args.topic} result for {args.month}. Latest {latest:%Y-%m}"
            if args.topic == "hygiene":
                message += ". Published audits: " + ", ".join(meta["audit_months"])
            raise Invalid(message)
        expected = ["ACT"] if args.topic == "hygiene" else list(LOCATIONS.values())
        locations = [LOCATIONS[args.location]] if args.location else expected
        result = [series[period][loc] for loc in locations if loc in series[period]]
        missing = [loc for loc in expected if loc not in series[period]]
        if not result:
            raise ValueError("Selected results absent or unverifiable")
        stale = (now.year - latest.year) * 12 + now.month - latest.month > 3
        note = ("Historical report. Reporting month identifies the published result. "
                "Measurement window and underlying counts are not given in the table.")
        if args.topic == "hygiene":
            note += " ACT-wide audits occur three times a year."
        meta.update(topic=args.topic, dashboard=DASHBOARD, timezone=TZ, report_month=period.strftime("%Y-%m"),
                    latest_data=latest.strftime("%Y-%m"), portal_update=total["max_updated_at"],
                    retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    stale=stale, total=len(rows), returned=len(result), paging_complete=True,
                    partial=bool(skipped or missing),
                    missing_locations=missing, note=("Latest period over three months behind. " if stale else "") + note)
        return result_envelope(result, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {TZ} time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify reported rates: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["report_month"], TZ, "| latest", m["latest_data"], "|", m["note"])
        print(f"{m['returned']}/{m['total']} table rows | {m['licence']} | {URL}")
        print(DASHBOARD, "| portal update", m["portal_update"], "| retrieved", m["retrieved_at"])
        if m.get("audit_months"):
            print("Published audits", ", ".join(m["audit_months"]))
        if m["partial"]:
            print("Partial. Missing locations", m["missing_locations"], "| skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["location"], r["measure"], r["monthly_outcome"], r["rate_unit"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
