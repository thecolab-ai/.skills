#!/usr/bin/env python3
"""Read advertised Astor Theatre sessions from the public iCalendar subscription."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.astortheatre.net.au/"
URL = ROOT + "?feed=astor-calendar"
OWNER = "The Astor Theatre"
ZONE = "Australia/Melbourne"
NOTE = ("Published programme only. Today's listings include earlier sessions. Durations cover the listed "
        "programme. Update time, changes, availability and coverage beyond the feed are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def session(fields, zone):
    value = fields["DTSTART;TZID=" + ZONE]
    start = datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=zone)
    if start.utcoffset() != start.replace(fold=1).utcoffset():
        raise ValueError("Unresolved Melbourne daylight saving time")
    url = fields["URL"]
    if not re.fullmatch(re.escape(ROOT + "sessions/" + start.date().isoformat()) + r"-\d+/?", url):
        raise ValueError("Unrecognised session link or date mismatch")
    duration = fields["DURATION"]
    if not re.fullmatch(r"PT(?:\d+H)?(?:\d+M)?", duration) or not re.search("[1-9]", duration):
        raise ValueError("Invalid programme duration")
    title = re.sub(r"\\([,;\\nN])", lambda m: " " if m[1] in "nN" else m[1], fields["SUMMARY"]).strip()
    if not title or not fields["UID"].strip():
        raise ValueError("Missing title or session ID")
    return dict(title=title, start=start.isoformat(), duration=duration, url=url)


def parse(text, zone):
    lines = re.sub(r"\r?\n[ \t]", "", text).strip().splitlines()
    if (not lines or lines[0] != "BEGIN:VCALENDAR" or lines[-1] != "END:VCALENDAR"
            or "X-WR-CALNAME:The Astor Calendar" not in lines or "\ufffd" in text):
        raise ValueError("Incomplete or unexpected Astor calendar")
    rows = []
    ids = set()
    fields = None
    for line in lines[1:-1]:
        if line == "BEGIN:VEVENT" and fields is None:
            fields = {}
        elif line == "END:VEVENT" and fields is not None:
            if fields["UID"] in ids:
                raise ValueError("Duplicate session ID")
            rows.append(session(fields, zone))
            ids.add(fields["UID"])
            fields = None
        else:
            key, sep, value = line.partition(":")
            if not sep or key.split(";")[0] in ("END", "BEGIN", "STATUS", "RRULE", "EXDATE", "RDATE", "RECURRENCE-ID"):
                raise ValueError("Unexpected calendar structure, status or recurrence")
            if fields is not None:
                if key in fields:
                    raise ValueError("Duplicate event field")
                fields[key] = value
    if fields is not None or not rows or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Empty, duplicate or incomplete sessions")
    return sorted(rows, key=lambda r: r["start"])


def lookup(args):
    zone = ZoneInfo(ZONE)
    today = datetime.now(zone).date().isoformat()
    if args.date is not None:
        try:
            if date.fromisoformat(args.date).isoformat() != args.date or args.date < today:
                raise ValueError()
        except ValueError:
            raise Invalid("Use today or a future Melbourne date in YYYY-MM-DD format") from None
    term = args.title.strip().casefold() if args.title is not None else ""
    if args.title is not None and not term:
        raise Invalid("Supply part of a title")
    text = nzfetch.fetch_text(URL, allowed_hosts={"www.astortheatre.net.au"}, timeout=20,
                              max_bytes=1000000, accept="text/calendar,*/*")
    rows = parse(text, zone)
    first, last = rows[0]["start"][:10], rows[-1]["start"][:10]
    if last < today:
        raise ValueError("Expired calendar")
    hits = [r for r in rows if r["start"][:10] >= today and (not args.date or r["start"][:10] == args.date)
            and term in r["title"].casefold()]
    if not hits:
        raise Invalid(f"No matching listings. First and last feed dates {first} and {last}. Coverage unknown.")
    meta = provenance(URL, OWNER, latest_data=last)
    meta.update(feed_first_date=first, feed_last_date=last, listed=len(rows), returned=len(hits),
                total_matches=len(hits), paging_complete=True, timezone=ZONE, updated_at=None, notice=NOTE)
    return result_envelope(hits, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="local start date YYYY-MM-DD")
    parser.add_argument("--title", help="part of advertised programme title")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Australia/Melbourne time zone data required", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. Try a home connection. {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        data = error_envelope(6, f"Invalid calendar. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(f"{meta['returned']} of {meta['listed']} sessions in {ZONE}. "
              f"Feed dates {meta['feed_first_date']} to {meta['feed_last_date']}.", NOTE)
        for row in data["results"]:
            print(row["start"], row["title"], row["duration"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
