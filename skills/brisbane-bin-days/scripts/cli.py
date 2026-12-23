#!/usr/bin/env python3
"""Read all distinct Brisbane residential bin schedules matching an address."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/bin-collection-calendar"
OWNER = "Brisbane City Council"
BRISBANE = timezone(timedelta(hours=10))
BINS = ("next_red_bin", "next_yellow_bin", "next_green_bin")
DATES = (*BINS, "items_out_on_footpath", "date_of_collection")
DAYS = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def label(value):
    clean = " ".join(value.upper().split())
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9 .'-]{0,99}", clean):
        raise argparse.ArgumentTypeError("expected a suburb, abbreviated street name or unit")
    return clean


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", required=True, type=label)
    p.add_argument("--street", type=label, help="as published, e.g. Brunswick St")
    p.add_argument("--number", help="house number including any suffix, e.g. 12A")
    p.add_argument("--unit", type=label, help="unit number (requires house number)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    filters = {"suburb": args.suburb}
    if args.street:
        filters["street_name"] = args.street
    if args.number is not None:
        match = re.fullmatch(r"([0-9]{1,6})([A-Z]?)", args.number.upper())
        if not match or not args.street:
            p.error("--number needs digits, optional letter suffix and --street")
        filters.update(house_number=match[1], house_number_suffix=match[2] or None)
    if args.unit:
        if not args.number:
            p.error("--unit requires --number")
        filters["unit_number"] = args.unit
    return filters


def query(filters):
    where = " and ".join(f'{k}="{v}"' if v is not None else f"{k} is null" for k, v in filters.items())
    group = ",".join((*filters, "collection_day", *DATES))
    return URL + "/records?" + urlencode(dict(where=where, group_by=group,
                                              select=group + ",count(*) as properties", limit=100))


def calendar_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T00:00:00(?:Z|\+00:00))?", value):
        raise ValueError("unexpected council calendar date")
    return date.fromisoformat(value[:10])


def parse(data, filters, today):
    count, rows = data["total_count"], data["results"]
    if type(count) is not int or not isinstance(rows, list) or count != len(rows) or count >= 100:
        raise ValueError("invalid or truncated schedule groups, narrow the address")
    if not rows:
        raise InvalidInput("no matching properties, check the suburb, street abbreviation and number")
    output = []
    for row in rows:
        if any(row[key] != value for key, value in filters.items()):
            raise ValueError("schedule outside requested address")
        if type(row["properties"]) is not int or row["properties"] < 1 or row["collection_day"] not in DAYS:
            raise ValueError("unexpected property count or collection day")
        dates = {key: calendar_date(row[key]) if row[key] is not None else None for key in DATES}
        for key in BINS:
            day = dates[key]
            if day is None or not 0 <= (day - today).days <= 14:
                raise ValueError(f"{key} missing, stale or outside the next fortnight")
            if day.weekday() != DAYS.index(row["collection_day"]):
                raise ValueError(f"{key} disagrees with collection weekday")
        start, week = dates["items_out_on_footpath"], dates["date_of_collection"]
        if start and week and start > week:
            raise ValueError("inconsistent large item collection dates")
        output.append(dict(properties=row["properties"], collection_day=row["collection_day"],
                           **{key: dates[key].isoformat() for key in BINS},
                           large_items_out_from=start.isoformat() if start else None,
                           large_items_week_start=week.isoformat() if week else None,
                           week_start_before_today=week < today if week else None))
    return output


def fetch(url):
    return nzfetch.fetch_json(url, timeout=10, allowed_hosts=[HOST], max_bytes=200000)


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | calendar processed {meta['latest_data']}")
    print(f"{meta['properties']} property records, {len(rows)} schedules (all groups, Brisbane AEST)")
    if len(rows) > 1:
        print("Multiple schedules match. Narrow the address before identifying a property's bins.")
    for row in rows:
        past = " (week already started)" if row["week_start_before_today"] else ""
        print(f"Records {row['properties']} | {row['collection_day']} | red {row['next_red_bin']} | "
              f"yellow {row['next_yellow_bin']} | green {row['next_green_bin']}\n"
              f"  Large items out from {row['large_items_out_from'] or 'unknown'} | "
              f"week starting {row['large_items_week_start'] or 'unknown'}{past}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        filters = arguments(argv)
        processed = fetch(URL)["metas"]["default"]["data_processed"]
        updated = datetime.fromisoformat(processed.replace("Z", "+00:00"))
        now = datetime.now(BRISBANE)
        if updated.tzinfo is None or not timedelta(0) <= now - updated <= timedelta(hours=48):
            raise ValueError("calendar processing time missing, stale or in the future")
        data = fetch(query(filters))
        today = datetime.now(BRISBANE).date()
        rows = parse(data, filters, today)
    except (InvalidInput, nzfetch.FetchError, KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid calendar: "}
        # The records URL can contain a residential address.
        detail = str(exc).replace(query(filters), URL) if isinstance(exc, nzfetch.FetchError) else str(exc)
        message = prefix.get(code, "") + detail
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=processed)
    meta.update(total_count=len(rows), properties=sum(r["properties"] for r in rows),
                paging_finished=True, multiple_schedules=len(rows) > 1, brisbane_date=today.isoformat())
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
