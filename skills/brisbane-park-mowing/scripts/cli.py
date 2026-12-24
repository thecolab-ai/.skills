#!/usr/bin/env python3
"""Look up Brisbane City Council park grass cutting records."""
import argparse
import json
import re
from urllib.parse import urlencode
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
OWNER = "Brisbane City Council"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/work-schedules-grass-cutting"
FIELDS = ("locationofgrasscutting,park_name,park_number,suburb,dateofcut,nextcutdate,partialcut,"
          "percentserviced,scheduledstartdate,scheduledenddate,uploaded_to_open_data_at")
NOTICE = ("Service records include unsuccessful visits. Next-cut dates and scheduled windows can "
          "differ, repeat or have passed. Plans can change. Null means unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    for name in ("park", "number", "suburb"):
        group.add_argument("--" + name, type=lambda s: s.strip().upper(), help="exact council " + name)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 10000 - args.limit:
        p.error("limit must be 1–100 with a nonnegative offset and sum at most 10000")
    term = args.park or args.number or args.suburb
    if not term or not re.fullmatch(r"[A-Z0-9 &'.,()/–-]{1,160}", term):
        p.error("supply a park name, number or suburb without query operators")
    args.columns = ["park_name", "locationofgrasscutting"] if args.park else ["park_number" if args.number else "suburb"]
    args.term = term
    return args


def day(value):
    if value is not None and date.fromisoformat(value).isoformat() != value:
        raise ValueError("invalid work date")
    return value


def record(raw, args, today):
    for key in ("park_name", "park_number", "suburb", "locationofgrasscutting", "partialcut"):
        text = raw[key]
        if text is None and key in ("park_name", "park_number"):
            continue
        if not isinstance(text, str) or not text.strip() or "\ufffd" in text:
            raise ValueError("invalid park or service field")
    if not any((raw[k] or "").upper() == args.term for k in args.columns):
        raise ValueError("unexpected record outside query")
    stamp = datetime.fromisoformat(raw["uploaded_to_open_data_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp.astimezone(BRISBANE).date() > today:
        raise ValueError("missing timezone or upload over 7 days old or in future")
    visit = day(raw["dateofcut"])
    start, end = day(raw["scheduledstartdate"]), day(raw["scheduledenddate"])
    percent = raw["percentserviced"]
    if not visit or visit > today.isoformat() or start and end and start > end:
        raise ValueError("inconsistent service dates")
    if percent is not None and (type(percent) is not int or not 0 <= percent <= 100):
        raise ValueError("invalid percent serviced")
    return dict(park=raw["park_name"], number=raw["park_number"], location=raw["locationofgrasscutting"],
                suburb=raw["suburb"], service_date=visit, service=raw["partialcut"], percent_serviced=percent,
                next_cut=day(raw["nextcutdate"]), scheduled_start=start, scheduled_end=end,
                uploaded_at=stamp.astimezone(timezone.utc).isoformat())


BRISBANE = timezone(timedelta(hours=10))


def parse(data, args, today):
    total, rows = data["total_count"], data["results"]
    if type(total) is not int or total < 0 or not isinstance(rows, list) or len(rows) != min(args.limit, max(0, total - args.offset)):
        raise ValueError("incomplete mowing page")
    if not rows:
        raise InvalidInput("no matching records in council feed" if not total else "offset outside results")
    results = [record(row, args, today) for row in rows]
    if any(a["service_date"] < b["service_date"] for a, b in zip(results, results[1:])):
        raise ValueError("unexpected record order")
    return results, total


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | {meta['warning']}")
    print(f"Brisbane AEST | {len(rows)} of {meta['total_count']} rows | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'end'}")
    for row in rows:
        r = {k: v if v is not None else "unknown" for k, v in row.items()}
        print(f"{r['service_date']} | {r['location']} ({r['number']}, {r['suburb']}) | "
              f"{r['service']} ({r['percent_serviced']}%) | next cut {r['next_cut']} | "
              f"scheduled {r['scheduled_start']} to {r['scheduled_end']} | uploaded {r['uploaded_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    try:
        args = arguments(argv)
        params = dict(select=FIELDS, where=" OR ".join(f'{k}="{args.term}"' for k in args.columns),
                      order_by="dateofcut desc,park_number,locationofgrasscutting,uploaded_to_open_data_at",
                      limit=args.limit, offset=args.offset)
        url += "/records?" + urlencode(params)
        data = nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=200_000)
        today = datetime.now(BRISBANE).date()
        rows, total = parse(data, args, today)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid mowing data: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    end = args.offset + len(rows)
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=max(r["uploaded_at"] for r in rows))
    meta.update(total_count=total, returned=len(rows), offset=args.offset, next_offset=end if end < total else None,
                paging_finished=end == total, partial=len(rows) < total, timezone="Australia/Brisbane", warning=NOTICE)
    if any((today - datetime.fromisoformat(r["uploaded_at"]).astimezone(BRISBANE).date()).days > 7 for r in rows):
        meta["warning"] += " Stale uploads over seven days old. Current schedule unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
