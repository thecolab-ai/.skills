#!/usr/bin/env python3
"""Read advertised 50 m lane periods and linked holiday hours for The Olympic."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "The Olympic Pools and Fitness Centre"
BASE = "https://theolympic.co.nz/"
LANES = BASE + "lane-space-and-availability/"
HOURS = BASE + "holiday-hours/"
WARNING = ("Undated recurring schedule. Overlapping periods may disagree. Never combine counts. "
           "Check the stated season only. Holiday closures override lane periods. Facility hours do not confirm pool access. "
           "Pool use ends 15 minutes before closing. Live availability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts=["theolympic.co.nz"], timeout=12, max_bytes=2_000_000)
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel="next"|>Load more<', page, re.I):
        raise ValueError("Incomplete or paginated page")
    return re.sub(r"(?is)<(script|style)\b.*?</\1>", "", page)


def lines(page):
    return [" ".join(html.unescape(s).split()) for s in re.split("<[^>]+>", page) if s.strip()]


def periods(page):
    items = lines(page)
    if "final 15 minutes" not in " ".join(items) or "6 lanes" not in " ".join(items):
        raise ValueError("Pool terms changed")
    a = items.index("Monday – Friday.") + 1
    b = items.index("Weekends", a)
    c = items.index("Saturday & Sunday.", b) + 1
    d = items.index("Learners Pool", c)
    rows = []
    for group in (items[a:b], items[c:d]):
        if not group or len(group) % 6:
            raise ValueError("Incomplete lane timetable")
        for i in range(0, len(group), 6):
            name, count, label, reserved, time, days = group[i:i+6]
            if (label != "open lanes" or not re.fullmatch("[0-6]", count)
                    or not re.fullmatch("[0-6] reserved", reserved)
                    or int(count) + int(reserved[0]) != 6
                    or not re.fullmatch(r"\d{1,2}:\d\d( [AP]M)? – \d{1,2}:\d\d [AP]M", time)
                    or not days or not name):
                raise ValueError("Unrecognised lane period")
            rows.append(dict(period=name, open_lanes=int(count), reserved_lanes=int(reserved[0]),
                             local_time=time, day_label=days))
    if len(rows) != items.count("open lanes") or len({r["period"] for r in rows}) != len(rows):
        raise ValueError("Unexpected or duplicate lane periods")
    return rows


def holiday(page):
    season, = [s for s in lines(page) if re.fullmatch(r"Summer 20\d\d – \d\d", s)]
    tables = re.findall("<table>(.*?)</table>", page, re.S)
    if len(tables) != 3 or page.count("<table") != 3:
        raise ValueError("Holiday timetable changed")
    rows = []
    for table in tables:
        entries = re.findall(r'<tr[^>]*><th scope="row">([^<]+)(?:<small>(.*?)</small>)?</th><td>(.*?)</td></tr>',
                             table, re.S)
        if not entries or len(entries) != table.count("<tr"):
            raise ValueError("Partial holiday hours")
        for date, note, hours in entries:
            day = " ".join(lines(date))
            time = " ".join(lines(hours))
            if not day or not time:
                raise ValueError("Missing holiday information")
            rows.append(dict(day_label=day, notice=" ".join(lines(note)) or None, facility_hours=time))
    return dict(source_url=HOURS, season=season, entries=rows, total=len(rows))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = LANES
    try:
        parser.parse_args(argv)
        page = fetch(url)
        rows = periods(page)
        meta = provenance(url, OWNER)
        extra = None
        if f'href="{HOURS}"' in page:
            url = HOURS
            extra = holiday(fetch(url))
            extra["retrieved_at"] = provenance(url, OWNER)["retrieved_at"]
        meta.update(weekly_periods=len(rows), holiday_schedule=extra, warning=WARNING, partial=True,
                    updated_at=None, time_zone="Pacific/Auckland", paging_complete=True)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else "Missing or changed pool schedule"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{LANES} | retrieved {meta['retrieved_at']} | Auckland time")
        print(WARNING)
        if extra:
            print(extra["source_url"], extra["retrieved_at"], extra["season"], extra["total"], "entries")
            for h in extra["entries"]:
                print(h["day_label"], h["notice"] or "", "facility hours", h["facility_hours"])
        else:
            print("Holiday hours and closures unknown.")
        print(len(rows), "recurring 50 m lane periods")
        for r in rows:
            print(r["period"], r["day_label"], r["local_time"], r["open_lanes"], "open",
                  r["reserved_lanes"], "reserved")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
