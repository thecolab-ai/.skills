#!/usr/bin/env python3
"""Search Brisbane City Council's daily extract of up to 2,000 events."""
import argparse
import json
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

DATASET = "brisbane-city-council-events"
SOURCE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/" + DATASET
EXPORT = (SOURCE + "/exports/json?select=subject,web_link,location,start_datetime,end_datetime,"
          "formatteddatetime,event_type,venue,venueaddress,cost,age,bookingsrequired,status,suburb")
PUBLISHER = "Brisbane City Council"
AEST = timezone(timedelta(hours=10))
SCOPE = ("Partial calendar. Daily extract of up to 2,000 events, including earlier sessions and "
         "booked-out listings. Times in Brisbane AEST (UTC+10), prices in AUD. Missing details, "
         "live availability and opening hours during multi-day events are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("event time lacks offset")
    return stamp.astimezone(AEST)


def event(row):
    start, end = timestamp(row["start_datetime"]), timestamp(row["end_datetime"])
    if end < start:
        raise ValueError("event ends before start")
    for key in ("subject", "formatteddatetime", "web_link"):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError("missing event " + key)
    if not re.fullmatch(r"https://www\.brisbane\.qld\.gov\.au/trumba\?trumbaEmbed=view%3Devent%26eventid%3D[0-9]+",
                        row["web_link"]):
        raise ValueError("unexpected council event link")
    for key in ("location", "venue", "venueaddress", "cost", "age", "bookingsrequired", "status", "suburb"):
        if row[key] is not None and not isinstance(row[key], str):
            raise ValueError("invalid " + key)
    tags = row["event_type"]
    if tags is not None and (not isinstance(tags, list) or not all(isinstance(t, str) for t in tags)):
        raise ValueError("invalid event categories")
    # Council uses both equal midnights and an exclusive next midnight for date-only events.
    last = (end - timedelta(microseconds=1)).date() if end > start else start.date()
    date_only = start.time() == end.time() == time.min
    return dict(title=row["subject"], url=row["web_link"], schedule=row["formatteddatetime"],
                first_date=start.date().isoformat(), last_date=last.isoformat(),
                start_local=None if date_only else start.isoformat(),
                end_local=None if date_only else end.isoformat(), venue=row["venue"], location=row["location"],
                address=row["venueaddress"], suburb=row["suburb"], cost=row["cost"], age=row["age"],
                bookings_required=row["bookingsrequired"], event_status=row["status"], categories=tags)


def load_events():
    options = dict(allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=3_500_000, same_page=True)
    info = empty_page.no_error(nzfetch.fetch_json(SOURCE, **options))
    default, custom = info["metas"]["default"], info["metas"]["custom"]
    count = default["records_count"]
    if ("error" in info or info["dataset_id"] != DATASET or default["license"] != "CC BY 4.0"
            or type(count) is not int or not 0 <= count <= 2000):
        raise ValueError("unexpected event dataset, licence or count")
    updated = date.fromisoformat(custom["last-updated-custom"])
    due = date.fromisoformat(custom["update-due-custom"])
    if not updated <= datetime.now(AEST).date() <= due or due - updated != timedelta(days=1):
        raise ValueError(f"stale or unexpected daily snapshot (updated {updated}, due {due})")
    raw = nzfetch.fetch_json(EXPORT, **options)
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError(f"incomplete extract, expected {count} events")
    events = [event(row) for row in raw]
    if len({r["url"] for r in events}) != count:
        raise ValueError("duplicate event links")
    return events, updated


def search(args):
    if not any((args.title, args.venue, args.on)) or any(
            x is not None and not x.strip() for x in (args.title, args.venue)):
        raise InputError("provide a title, --venue or --on and non-empty search terms")
    if not 1 <= args.limit <= 2000:
        raise InputError("--limit must be 1 to 2000")
    day = args.on
    if day == "today":
        day = datetime.now(AEST).date().isoformat()
    elif day is not None:
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            raise InputError("--on expects today or YYYY-MM-DD") from None
    events, updated = load_events()
    matches = []
    for row in events:
        if day and not row["first_date"] <= day <= row["last_date"]:
            continue
        if args.title and args.title.strip().casefold() not in row["title"].casefold():
            continue
        if args.venue and not any(args.venue.strip().casefold() in (row[k] or "").casefold()
                                  for k in ("venue", "location", "address", "suburb")):
            continue
        matches.append(row)
    if events and not matches:
        raise InputError(f"no match in the partial {updated} extract of {len(events)} events. Other events unknown")
    matches.sort(key=lambda r: (r["first_date"], r["start_local"] or "", r["title"], r["url"]))
    kept = matches[:args.limit]
    meta = provenance(EXPORT, PUBLISHER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(source_records=len(events), latest_start_date=max((r["first_date"] for r in events), default=None),
                on=day, matched=len(matches), returned=len(kept), truncated=len(matches) > len(kept),
                export_complete=True, calendar_complete=False, scope=SCOPE + ("" if events else " No events listed in this extract. Whether any are on is unknown."))
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['returned']} of {meta['matched']} matches | updated {meta['latest_data']}")
    print(f"{EXPORT} (retrieved {meta['retrieved_at']})")
    print(meta["scope"])
    for row in payload["results"]:
        print(f"\n{row['title']} | {row['schedule']}")
        print(row["address"] or row["venue"] or row["location"] or "Venue unknown")
        for key in ("event_status", "bookings_required", "cost", "age"):
            print(key.replace("_", " ").capitalize() + ":", row[key] or "unknown")
        print(row["url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False)
    cmd.add_argument("title", nargs="?", help="part of event title")
    cmd.add_argument("--on", help="today or YYYY-MM-DD in Brisbane, including ongoing events")
    cmd.add_argument("--venue", help="part of venue, location, address or suburb")
    cmd.add_argument("--limit", type=int, default=10)
    cmd.add_argument("--json", action="store_true")
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if "--json" in argv:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"event data error: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
