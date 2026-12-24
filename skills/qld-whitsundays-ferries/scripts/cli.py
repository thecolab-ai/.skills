#!/usr/bin/env python3
"""Read Cruise Whitsundays Resort Connections timetables by published route group."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Cruise Whitsundays"
URL = "https://www.cruisewhitsundays.com/island-transfers-timetable/current/"
GROUPS = {
    "airlie-hamilton": ("Airlie Beach to Hamilton Island", "Hamilton Island to Airlie Beach"),
    "airlie-daydream": ("Airlie Beach to Daydream Island", "Daydream Island to Airlie Beach"),
    "airport": ("Resort Connections to Hamilton Island Airport",
                "After your flight: Resort Connections from Hamilton Island Airport"),
    "daydream-hamilton": ("Daydream Island to Hamilton Island", "Hamilton Island to Daydream Island"),
    "shute": ("From Shute Harbour", "To Shute Harbour"),
}
TIME = r"(?:[1-9]|1[012]):[0-5]\d[ap]m"
NOTICE = ("Queensland local time (AEST, UTC+10). Timetable only. End date, service days, live operation "
          "and connections unknown. Hamilton Island Marina and Airport are distinct. Read the notes.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def minutes(value):
    if not re.fullmatch(TIME, value):
        raise ValueError("Invalid clock time")
    t = datetime.strptime(value, "%I:%M%p")
    return t.hour * 60 + t.minute


def grid(table, group, index):
    title, = re.findall(r'<caption class="table_header">(.*?)</caption>', table, re.S)
    caption = clean(title)
    if caption != GROUPS[group][index]:
        raise ValueError("Changed or reordered direction")
    head, *rows = re.findall("<tr>(.*?)</tr>", table, re.S)
    if not rows or table.count("<tr") != len(rows) + 1 or table.count("</tr>") != len(rows) + 1:
        raise ValueError("Incomplete direction")
    labels = [clean(x) for x in re.findall("<th>(.*?)</th>", head, re.S)]
    if group == "airport":
        expected = (["Departs Airlie Beach", "Departs Daydream Island", "Arrives at airport"],
                    ["Departs Airport", "Arrives Daydream Island", "Arrives Airlie Beach"])[index]
    else:
        expected = ["Departs", "Arrives"]
        if group == "shute":
            expected.append(("To", "From")[index])
        elif group != "airlie-daydream":
            expected.append("Route")
    if [v + "s" if v in ("Depart", "Arrive") else v for v in labels] != expected:
        raise ValueError("Unexpected timetable columns")
    results = []
    previous = -1
    for row in rows:
        values = [clean(x) for x in re.findall("<td>(.*?)</td>", row, re.S)]
        if (len(values) != len(labels) or not all(values) or clean(row) != " ".join(values)
                or row.count("<td") != len(labels)):
            raise ValueError("Missing or shifted sailing fields")
        times = [minutes(x) for x in values[:3 if group == "airport" else 2]]
        if times[0] <= previous or any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("Unexpected departure or arrival order")
        if group == "shute" and not values[2].startswith(("Daydream Island", "Hamilton Island")):
            raise ValueError("Unknown Shute Harbour endpoint")
        if labels[-1] == "Route" and values[2] != "Direct" and not values[2].startswith("via "):
            raise ValueError("Unknown route description")
        previous = times[0]
        results.append(dict(zip(labels, values)))
    return caption, results


def parse(page, now):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next""", page)
            or page.count("<table") != page.count("</table>") or page.count("<table") != 2 * len(GROUPS)):
        raise ValueError("Unexpected or incomplete timetable page")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.utcoffset() is None or modified > now:
        raise ValueError("Invalid page timestamp")
    label, = re.findall(r"Timetable valid from (\d{1,2}(?:st|nd|rd|th) [A-Za-z]+ \d{4})\.", page)
    valid = datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th) ", " ", label), "%d %B %Y").date()
    if valid > now.date():
        raise ValueError("Timetable not yet effective")
    panels = page.split('<div class="t-copy table_description">')[1:]
    tables = []
    for group, panel in zip(GROUPS, panels, strict=True):
        description = clean(panel.split("</div>", 1)[0])
        if not description:
            raise ValueError("Missing route description")
        pieces = re.split(r'<table class="table">(.*?)</table>', panel, flags=re.S)
        if len(pieces) != 5:
            raise ValueError("Expected both directions")
        for index, (raw, tail) in enumerate(zip(pieces[1::2], pieces[2::2], strict=True)):
            caption, rows = grid(raw, group, index)
            note, = re.findall(r'<div class="t-note table_foot-note">(.*?)</div>', tail, re.S)
            note = clean(note)
            if group == "airport":
                marker = ("Departure from Shute Harbour", "Departure to Shute Harbour")[index]
                if (not note.startswith(marker) or "Advance bookings" not in note or
                        "Holiday Home guests only" not in description or "connecting with flights" not in description):
                    raise ValueError("Missing airport restrictions or Shute Harbour departures")
                start, end = re.findall(r"\b" + TIME + r"\b", note)
                if "Departs: " + start not in note or "Arrives: " + end not in note or minutes(start) >= minutes(end):
                    raise ValueError("Invalid Shute Harbour airport times")
            elif group == "airlie-daydream":
                if "Daydream Island Escapes" not in note:
                    raise ValueError("Missing day visit conditions")
            elif "Hamilton Island Marina" not in note or (group != "shute" and "connecting with flights" not in note):
                raise ValueError("Missing marina conditions")
            tables.append(dict(group=group, direction=caption, description=description,
                               rows=rows, row_count=len(rows), note=note))
    return tables, valid, stamp


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=GROUPS, nargs="?", help="omit for all route groups")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.cruisewhitsundays.com"}, timeout=16, max_bytes=600000, same_page=True)
        now = datetime.now(ZoneInfo("Australia/Brisbane"))
        tables, valid, stamp = parse(page, now)
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Resort Connections timetable: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Missing Australia/Brisbane time zone"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        selected = [r for r in tables if not args.group or r["group"] == args.group]
        if args.group == "shute":
            selected += [r for r in tables if r["group"] == "airport"]
        warning = NOTICE
        if (now.date() - valid).days > 365:
            warning += " Schedule over a year old. May be stale."
        meta = provenance(URL, OWNER, latest_data=valid.isoformat(), retrieved_at=now.isoformat())
        meta.update(total=len(tables), returned=len(selected), paging_complete=True, zone="Australia/Brisbane",
                    warning=warning, page_modified=stamp)
        data = result_envelope(selected, meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], "modified", stamp)
        print(len(selected), "of", len(tables), "tables | valid from", valid, "|", warning)
        for t in selected:
            print(t["direction"], "|", t["row_count"], "rows")
            print(t["description"])
            print(" | ".join(t["rows"][0]))
            for row in t["rows"]:
                print(" | ".join(row.values()))
            print(t["note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
