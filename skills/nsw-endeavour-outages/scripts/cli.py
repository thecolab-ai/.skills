#!/usr/bin/env python3
"""Find Endeavour Energy incidents by NSW suburb or postcode."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.endeavourenergy.com.au"
BASE = "https://data.endeavourenergy.com.au/api/explore/v2.1/catalog/datasets/"
SOURCES = {"unplanned": "outagecustomerlive", "planned": "plannedoutagecustomer"}
PAGE_SIZE = 100
FIELDS = ("incident_id,outage_type,incident_status,cityname,postcode,cause,customers_affected,updated_at,"
          "start_date_time,end_date_time,est_restore_time,outage_cause_sub")
QUERY = urlencode({"select": FIELDS + ",count(*) as n", "group_by": FIELDS,
                   "order_by": "incident_id,cityname,postcode", "limit": PAGE_SIZE})
FETCH = dict(allowed_hosts={HOST}, timeout=15, max_bytes=3_000_000)
OWNER = "Endeavour Energy"
LICENCE = "Open Database License (ODbL) 1.0"
NOTICE = ("Reported list only. Individual supply unknown. Excludes separate single-premise feed. "
          "Customer counts cover the whole incident, not individual areas. "
          "Area counts are source rows. Times have no verified zone. Freshness check assumes UTC for "
          "the feed update only. Restoration estimates can be past or change.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def now():
    return datetime.now(timezone.utc)


def field(row, key):
    value = row[key]
    if not isinstance(value, str) or value.strip() in ("", "None") or "\ufffd" in value:
        raise ValueError(f"Invalid {key}")
    return value.strip()


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def read_json(url):
    raw, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **FETCH)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested page or filters")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def grouped(url):
    rows = []
    total = None
    seen = set()
    while total is None or len(rows) < total:
        if len(rows) >= 10000:
            raise ValueError("Reached outage query limit without confirming the last page")
        page = read_json(url + f"&offset={len(rows)}")
        if not isinstance(page, dict) or set(page) != {"total_count", "results"}:
            raise ValueError("Unexpected grouped outage response")
        count = page["total_count"]
        if type(count) is not int or not 0 <= count <= 10000:
            raise ValueError("Invalid group count. Outage coverage unknown")
        # Grouped responses can report the page size as total_count. Only a
        # larger first count establishes a total for the whole query.
        if not rows and count > PAGE_SIZE:
            total = count
        if total is not None and count != total:
            raise ValueError("Group count changed while paging")
        expected = min(PAGE_SIZE, total - len(rows)) if total is not None else count
        chunk = page["results"]
        if not isinstance(chunk, list) or len(chunk) != expected or expected > PAGE_SIZE:
            raise ValueError("Incomplete outage page")
        keys = {(r["incident_id"], r["cityname"], r["postcode"]) for r in chunk
                if isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("incident_id", "cityname", "postcode"))}
        if seen & keys:
            raise ValueError("Overlapping outage pages")
        seen.update(keys)
        rows.extend(chunk)
        if len(chunk) < PAGE_SIZE:
            break
    return rows


def optional(row, name):
    value = row.get(name)
    if value is None or (isinstance(value, str) and value.strip() in ("", "None")):
        return None
    return field(row, name)


def source_time(row, name):
    value = optional(row, name)
    if not value or value == "1970-01-01 00:00":
        return None
    datetime.strptime(value, "%Y-%m-%d %H:%M")
    return value


def incident(key, groups):
    record = None
    areas = {}
    for row in groups:
        area = field(row, "cityname"), field(row, "postcode")
        if not re.fullmatch(r"[0-9]{4}", area[1]) or area in areas:
            raise ValueError("Invalid or duplicate area")
        count, n = row["customers_affected"], row["n"]
        if type(count) is not int or count < 1 or type(n) is not int or n < 1:
            raise ValueError("Invalid or missing incident counts")
        details = dict(incident_id=key, incident_status=field(row, "incident_status"),
                       cause=optional(row, "cause"), incident_customers=count)
        if record and record != details:
            raise ValueError("Conflicting incident rows")
        record = details
        areas[area] = dict(suburb=area[0], postcode=area[1], source_rows=n)
    area_coverage_complete = sum(a["source_rows"] for a in areas.values()) == record["incident_customers"]
    # Supplementary fields can be unusable even when every area and count checks out.
    for name in ("outage_cause_sub", "start_date_time", "end_date_time", "est_restore_time"):
        read = optional if name == "outage_cause_sub" else source_time
        try:
            value, = {read(row, name) for row in groups}
        except ValueError:
            record.setdefault("withheld_fields", []).append(name)
            value = None
        record[name] = value
    return dict(record, areas=list(areas.values()), area_coverage_complete=area_coverage_complete)


def skip_notice(skipped):
    return f" Skipped {len(skipped)} incomplete incidents or groups ({', '.join(skipped)})." if skipped else ""


def incidents(rows, kind):
    groups, stamps, skipped = {}, set(), []
    invalid = set()
    for position, row in enumerate(rows, 1):
        # A readable clock is evidence of a refresh even on an unusable group.
        try:
            stamp = datetime.strptime(field(row, "updated_at"), "%Y-%m-%d %H:%M")
            stamps.add(stamp)
        except (ValueError, KeyError, TypeError):
            stamp = None
        try:
            key = field(row, "incident_id")
        except (ValueError, KeyError, TypeError):
            skipped.append(f"group {position}")
            continue
        groups.setdefault(key, []).append(row)
        if stamp is None or row.get("outage_type") != kind.upper():
            invalid.add(key)
    records = []
    for key, items in groups.items():
        try:
            if key in invalid:
                raise ValueError("Unexpected outage type or update time")
            records.append(incident(key, items))
        except (KeyError, TypeError, ValueError):
            # A missing area would give a misleading incident-wide answer.
            skipped.append(key)
    if not records:
        raise ValueError("No verifiable incident groups." + skip_notice(skipped))
    if len(stamps) != 1:
        raise ValueError("Incomplete or changing feed, try again after the next refresh")
    stamp = stamps.pop()
    age = now().replace(tzinfo=None) - stamp
    if age < timedelta(0):
        raise ValueError(f"Future {kind} feed updated at {stamp} (UTC assumed)")
    source_rows = sum(area["source_rows"] for record in records for area in record["areas"])
    return records, stamp, source_rows, age, skipped


def matches(term, area):
    suburb, postcode = plain(area["suburb"]), area["postcode"]
    return term in (suburb, postcode, f"{suburb} {postcode}", f"{suburb} nsw {postcode}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--type", choices=SOURCES, default="unplanned")
    parser.add_argument("--area", help="exact suburb, four-digit postcode or both (default all)")
    parser.add_argument("--json", action="store_true")
    url = BASE + SOURCES["unplanned"]

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
        else:
            print(f"{message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = plain(args.area.replace(",", " ")) if args.area is not None else None
        if term == "":
            raise InputError("Supply a suburb name or postcode")
        dataset = BASE + SOURCES[args.type]
        url = dataset + "/records?" + QUERY
        rows = grouped(url)
        url += "&offset=0"
        if rows:
            records, stamp, total, age, skipped = incidents(rows, args.type)
        else:
            records, stamp, total, age, skipped = [], None, 0, None, []
        minutes = 30 if args.type == "unplanned" else 120
        warning = NOTICE + skip_notice(skipped)
        if not rows:
            warning = "No incidents listed. Supply and feed update time unknown. " + warning
        elif age > timedelta(minutes=minutes):
            warning = f"Stale feed, over {minutes} minutes old. Current outages unknown. " + warning
        selected = [r for r in records if not term or any(
            matches(term, area) for area in r["areas"])]
        incomplete = [r["incident_id"] for r in records if not r["area_coverage_complete"]]
        if incomplete:
            warning += (f" Incomplete area coverage for {', '.join(incomplete)}: "
                        "grouped rows do not match incident customer totals.")
            if term:
                warning += " Other matches may be missing."
        for item in selected:
            if "withheld_fields" in item:
                warning += (f" Withheld invalid or conflicting fields for {item['incident_id']} "
                            f"({', '.join(item['withheld_fields'])}).")
        if rows and not selected:
            if skipped:
                raise ValueError("Cannot verify area in partial feed." + skip_notice(skipped))
            if incomplete:
                raise ValueError("Cannot verify area in feed with incomplete area coverage.")
            raise InputError("No matching area in this feed. Check spelling and network. Supply unknown.")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return fail(6, f"Invalid outage feed: {exc}")

    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat() if stamp else None)
    meta.update(dataset_url=dataset, outage_type=args.type, source_rows=total,
                complete=not skipped and not (term and incomplete),
                skipped_count=len(skipped), skipped=skipped,
                source_groups=len(rows), paging_complete=True, total_incidents=len(records), returned=len(selected), warning=warning)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"{OWNER} {args.type} feed updated {stamp.isoformat() if stamp else 'unknown'} | "
              f"{len(selected)}/{len(records)} incidents, all groups checked")
        print(warning)
        for r in selected:
            areas = ", ".join(f"{a['suburb']} {a['postcode']} (rows {a['source_rows']})" for a in r["areas"])
            print(f"{r['incident_id']} | {areas} | {r['incident_status']} | {r['cause'] or 'unknown'} | "
                  f"Incident customers {r['incident_customers']}")
            if r["outage_cause_sub"] and r["outage_cause_sub"] != r["cause"]:
                print("Cause detail", r["outage_cause_sub"])
            for name, label in (("start_date_time", "Start"), ("end_date_time", "End"),
                                ("est_restore_time", "Estimated restoration")):
                if r[name]:
                    print(label, r[name], "(source time, zone unknown)")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
