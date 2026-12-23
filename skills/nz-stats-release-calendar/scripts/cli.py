#!/usr/bin/env python3
"""Read upcoming scheduled releases from the Stats NZ iCalendar export."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

URL = "https://www.stats.govt.nz/release-calendar/calendar-export"
ZONE = "Pacific/Auckland"
NOTICE = "Scheduled times can change. Export update time and coverage beyond the listed events are unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_calendar(text):
    # This export has one local DTSTART per release, without recurrence rules.
    text = re.sub(r"\r?\n[ \t]", "", text).replace("\r\n", "\n").strip()
    if not text.startswith("BEGIN:VCALENDAR\nVERSION:2.0\n") or not text.endswith("\nEND:VCALENDAR"):
        raise ValueError("Missing or truncated Stats NZ calendar")
    head, *events = text.removesuffix("\nEND:VCALENDAR").split("BEGIN:VEVENT\n")
    if (not events or not head.endswith("END:VTIMEZONE\n") or "TZID:Pacific/Auckland\n" not in head
            or "\ufffd" in text or text.count("END:VEVENT") != len(events)):
        raise ValueError("Empty or changed Stats NZ calendar")
    rows = []
    seen = set()
    for event in events:
        lines = event.strip().splitlines()
        if not lines or lines[-1] != "END:VEVENT":
            raise ValueError("Incomplete event")
        fields = {}
        for line in lines[:-1]:
            key, _, value = line.partition(":")
            if not value.strip() or key in fields:
                raise ValueError("Empty or duplicate calendar field")
            fields[key] = value.strip()
        if set(fields) != {"UID", "SUMMARY", *(f"{k};TZID={ZONE}" for k in ("DTSTAMP", "DTSTART", "DTEND"))}:
            raise ValueError("Unexpected event fields or time zone")
        uid = fields["UID"]
        if not re.fullmatch(r"[0-9]+@https://www\.stats\.govt\.nz/", uid) or uid in seen:
            raise ValueError("Unknown or duplicate Stats NZ release ID")
        seen.add(uid)
        raw = fields[f"DTSTART;TZID={ZONE}"]
        if not re.fullmatch(r"[0-9]{8}T[0-9]{6}", raw):
            raise ValueError("Invalid calendar start")
        when = datetime.strptime(raw, "%Y%m%dT%H%M%S").replace(tzinfo=nztime.NZ)
        title = re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1] in "nN" else m[1], fields["SUMMARY"])
        rows.append({"release_id": uid.split("@")[0], "title": title,
                     "scheduled_at": when.isoformat(), "zone": when.tzname()})
    return sorted(rows, key=lambda row: row["scheduled_at"])


def meta():
    return provenance(URL, "Stats NZ", licence="CC BY 4.0 unless otherwise stated")


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="Case-insensitive part of the official title")
    parser.add_argument("--month", help="NZ publication month YYYY-MM")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        title = (args.title or "").strip().casefold()
        if args.title is not None and not title:
            raise InputError("Supply a release title")
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM for the release month")
        text = nzfetch.fetch_text(URL, allowed_hosts={"www.stats.govt.nz"}, timeout=30, max_bytes=1_000_000)
        rows = parse_calendar(text)
        now = nztime.now()
        future = [row for row in rows if datetime.fromisoformat(row["scheduled_at"]) >= now]
        if not future:
            raise ValueError("Stale calendar. No upcoming releases in export.")
        matches = [row for row in future if title in row["title"].casefold()
                   and row["scheduled_at"].startswith(args.month or "")]
        info = dict(meta(), time_zone=ZONE, source_updated_at=None, notice=NOTICE, paging_complete=True,
                    total_events=len(rows), upcoming=len(future), matched=len(matches),
                    first_upcoming=future[0]["scheduled_at"], last_upcoming=future[-1]["scheduled_at"])
        if not matches:
            return error_envelope(2, "No upcoming match in this export. Check the title and release month.", info)
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), meta())


def main(argv):
    result = read(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"Stats NZ | {URL} | retrieved {info['retrieved_at']} | {info['licence']}")
        print(f"{info['matched']} matches from {info['upcoming']} upcoming releases "
              f"({info['total_events']} events in complete download, Pacific/Auckland)")
        print(NOTICE)
        for row in result["results"]:
            print(row["scheduled_at"], row["zone"], row["title"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
