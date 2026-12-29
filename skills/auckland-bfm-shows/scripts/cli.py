#!/usr/bin/env python3
"""Read the weekly Auckland 95bFM timetable, checking both published views."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

BASE = "https://95bfm.com"
URL = BASE + "/shows"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SHORT = [day[:3].lower() for day in DAYS]
NOTE = ("Undated weekly schedule in Pacific/Auckland time. Day is the start day. "
        "Actual broadcasts and one-off changes are unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def hour(label):
    if not re.fullmatch(r"(?:[1-9]|1[012])[ap]m", label):
        raise ValueError("unrecognised hour")
    return int(label[:-2]) % 12 + (12 if label.endswith("pm") else 0)


def programme(times, path, title):
    start, end = (t.strip() for t in times.split("-"))
    title = " ".join(html.unescape(title).split())
    if not title or "\ufffd" in title or not re.fullmatch(r"/show/(?:[A-Za-z0-9_-]|%[a-fA-F0-9]{2})+", path):
        raise ValueError("missing title or invalid link")
    if not re.fullmatch(r"/show/[\w-]+", unquote(path, errors="strict")) or start == end:
        raise ValueError("unexpected link or empty slot")
    return start, dict(title=title, end=end, ends_next_day=hour(end) < hour(start),
                       url=BASE + path)


def parse(page):
    page = visible_html(page, markers={"comment": lambda text: "<!-- /.block -->" if text == " /.block " else ""})
    if ("<title>Shows | 95bFM</title>" not in page or "</html>" not in page
            or re.search(r'\brel\s*=\s*["\x27]?next\b|class="[^"]*pager|load more', page, re.I)):
        raise ValueError("incomplete or paged timetable")
    grid, = re.findall(r'<table class="table table-striped sticky-enabled">(.*?)</table>', page, re.S)
    mobile, = re.findall(r'id="block-views-custom-view-shows-mobile-block"(.*?)<!-- /.block -->', page, re.S)
    slots, skipped = {}, []

    def add(day, start, view, show):
        entries = slots.setdefault((day, start), {})
        if view in entries:
            raise ValueError("repeated start")
        entries[view] = show

    # A grid cell may cover several weekdays (e.g. weekday breakfast).
    if re.findall(r'<th class="th-\w+[^"]*">([^<]+)</th>', grid) != ["Time", *DAYS]:
        raise ValueError("changed grid headings")
    cells = re.findall(r'<td class="td-day-(\w+) td-time-(\w+)[^"]*"([^>]*)>(.*?)</td>', grid, re.S)
    if not cells or len(cells) != grid.count('class="td-day-'):
        raise ValueError("incomplete grid")
    for day, slot, attrs, body in cells:
        if not body.strip():
            continue
        try:
            first = SHORT.index(day)
            span = re.search(r'colspan="(\d+)"', attrs)
            count = int(span[1]) if span else 1
            if count < 1 or first + count > 7:
                raise ValueError("invalid weekday span")
            times, = re.findall(r'class="timefield-minical-times">\s*([^<]+)</div>', body)
            link = re.search(r'<a href="' + re.escape(BASE) + r'(/show/[^"#]+)#profile-show_details">([^<]+)</a>', body)
            if not link:
                raise ValueError("missing show link")
            start, show = programme(times, *link.groups())
            if start != slot:
                raise ValueError("grid time mismatch")
            for weekday in DAYS[first:first + count]:
                add(weekday, start, "grid", show)
        except ValueError as exc:
            skipped.append(f"Grid {day} {slot}: {exc}")

    groups = re.split(r'<div\s+class="show-day show-day--', mobile)[1:]
    if len(groups) != 7:
        raise ValueError("incomplete week")
    for day, code, group in zip(DAYS, SHORT, groups):
        if not re.match(code + r'(?: show-day--today)?"><h3>' + day + r'</h3>', group):
            raise ValueError("unexpected day order")
        cards = re.split(r'<div\s+class="show show--', group)[1:]
        if not cards:
            raise ValueError(f"no shows for {day}")
        for pos, card in enumerate(cards, 1):
            try:
                seconds, = re.findall(r'^(\d+)(?: show--now)?">', card)
                times, = re.findall(r'class="show--times">([^<]+)</div>', card)
                link, = re.findall(r'class="show--label"><a href="([^"]+)">([^<]+)</a>', card)
                start, show = programme(times, *link)
                if int(seconds) != hour(start) * 3600:
                    raise ValueError("list time mismatch")
                add(day, start, "list", show)
            except ValueError as exc:
                skipped.append(f"List {day} item {pos}: {exc}")

    rows = []
    for day, start in sorted(slots, key=lambda k: (DAYS.index(k[0]), hour(k[1]))):
        views = slots[day, start]
        grid_show, list_show = views.get("grid"), views.get("list")
        if grid_show and list_show and dict(grid_show, url=unquote(grid_show["url"])) == dict(
                list_show, url=unquote(list_show["url"])):
            versions = [dict(grid_show, view="both")]
        else:
            versions = [dict(show, view=view) for view, show in views.items()]
        rows.append(dict(day=day, start=start, listings=versions, conflict=len(versions) > 1))
    if not rows or not any("grid" in s for s in slots.values()) or not any("list" in s for s in slots.values()):
        raise ValueError("no readable timetable in one or both views")
    return rows, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", choices=DAYS, type=str.title, help="weekday the show starts")
    parser.add_argument("--search", help="case-insensitive show title fragment")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "95bFM")
    try:
        args = parser.parse_args(argv)
        query = plain(args.search)
        if args.search is not None and not query:
            raise Invalid("Supply a nonempty show title fragment")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"95bfm.com"}, timeout=15,
                                            max_bytes=1_000_000, expect_json=False)
        if final.partition("#")[0] not in (URL, URL + "/"):
            raise ValueError("Unexpected shows redirect")
        page = raw.decode("utf-8")
        meta = provenance(URL, "95bFM")
        rows, skipped = parse(page)
        selected = [r for r in rows if (not args.day or r["day"] == args.day)
                    and any(query in plain(v["title"]) for v in r["listings"])]
        single = [f"{r['day']} {r['start']}" for r in rows
                  if not r["conflict"] and r["listings"][0]["view"] != "both"]
        meta.update(total=len(rows), returned=len(selected), paging_complete=True, latest_data=None,
                    time_zone="Pacific/Auckland", note=NOTE, skipped=skipped, skipped_count=len(skipped),
                    single_view=single, partial=bool(single or skipped),
                    conflicts=sum(r["conflict"] for r in selected))
        if not selected and skipped:
            raise ValueError("Skipped entries may match the search or day.")
        if not selected:
            raise Invalid("No matching verified start." + (" Timetable partial." if meta["partial"] else ""))
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify 95bFM timetable: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("95bFM", URL, "retrieved", m["retrieved_at"])
        print(f"{m['returned']} of {m['total']} slots.", NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped"], "Single view only", m["single_view"])
        for row in data["results"]:
            if row["conflict"]:
                print("Conflicting listings for this slot. Actual timing unknown.")
            for item in row["listings"]:
                suffix = " (next day)" if item["ends_next_day"] else ""
                print(f"{row['day']} {row['start']} - {item['end']}{suffix} [{item['view']}]",
                      item["title"], item["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
