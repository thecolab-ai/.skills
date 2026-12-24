#!/usr/bin/env python3
"""Read the Cocos Keeling Islands Visitor Centre's weekly ferry tables."""
import argparse
from datetime import datetime, timezone, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOST = "cocoskeelingislands.com.au"
URL = f"https://{HOST}/what-to-know-before-you-come/ferry-timetable/"
OWNER = "Cocos Keeling Islands Visitor Centre"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
ISLANDS = {"Home Island", "West Island", "Direction Island"}
WARNING = ("Weekly web tables only. Service on any date is unknown. Tables repeat some legs. "
           "Coverage may be partial, especially Saturday Direction Island where the PDF has differed.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def read_tables(section):
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
    if len(tables) != section.count("<table") or len(tables) != section.count("</table>"):
        raise ValueError("Incomplete tables")
    rows, skipped, seen = [], [], set()
    for table in tables:
        header, = re.findall(r'<th colspan="(\d+)">(.*?)</th>', table, re.S)
        width, title = int(header[0]), clean(header[1])
        day = title.removeprefix("Direction Island – ")
        if day not in DAYS or title in seen or width < 2:
            raise ValueError("Unexpected timetable heading")
        seen.add(title)
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        tr = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        if not tr or len(tr) != body.count("<tr") or len(tr) != body.count("</tr>"):
            raise ValueError(f"Incomplete table: {title}")
        for i, record in enumerate(tr, 1):
            cells = [clean(x) for x in re.findall(r"<td>(.*?)</td>", record, re.S)]
            origin, _, destination = (cells[0] if cells else "").partition(" to ")
            times = [t for t in cells[1:] if t]
            if (len(cells) != width or record.count("<td") != width or record.count("</td>") != width
                    or origin not in ISLANDS or destination not in ISLANDS or origin == destination
                    or not times or not all(re.fullmatch(r"(?:1[0-2]|0?[1-9])[:.][0-5]\d[ap]m", t, re.I)
                                            for t in times)):
                skipped.append(f"{title} row {i}")
                continue
            rows.append(dict(day=day, table=title, origin=origin, destination=destination,
                             departures=times))
    expected = set(DAYS[:6]) | {"Direction Island – Thursday", "Direction Island – Saturday"}
    if not expected <= seen or not rows:
        raise ValueError("Missing weekly service tables")
    return rows, skipped


def parse(page, day):
    if ("</html>" not in page or "\ufffd" in page or
            re.search(r"""rel=['"]next|page-numbers|load more""", page, re.I)):
        raise ValueError("Incomplete or paged timetable")
    empty_page.no_next_page(page)
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if stamp.tzinfo is None or stamp > now:
        raise ValueError("Invalid page timestamp")
    pdf, = re.findall(r'href="(https://cocoskeelingislands\.com\.au/app/uploads/[\w./-]+\.pdf)"', page)
    (price, ferry, bus), = re.findall(
        r"<h2>Price</h2>(.*?)<h2>Ferry Service</h2>(.*?)<h2>Bus Service</h2>(.*?)</section>", page, re.S)
    fares = [clean(line) for line in re.split(r"<br\s*/?>", price)]
    notes = [clean(line) for line in re.findall(r"<p>(.*?)</p>", bus, re.S) if clean(line)]
    if (len(fares) != 2 or not all(re.fullmatch(mode + r": \$\d+(?:\.\d{2})?(?: AUD)? one way", fare)
                                  for mode, fare in zip(("Ferry", "Bus"), fares))
            or not all(key in " ".join(notes).lower() for key in ("jetty", "minutes", "public holidays"))
            or page.count("<table") != ferry.count("<table")):
        raise ValueError("Unrecognised fares, bus notes or tables")
    if clean(re.sub(r"<table\b[^>]*>.*?</table>", "", ferry, flags=re.S)) or " ".join(notes) != clean(bus):
        raise ValueError("Unexpected timetable notices")
    rows, skipped = read_tables(ferry)
    selected = [r for r in rows if not day or day == r["day"]]
    warnings = [WARNING]
    if now - stamp > timedelta(days=365):
        warnings.append("Page revision is over a year old. Timetable may be stale.")
    meta = provenance(URL, OWNER, latest_data=modified, licence="© Cocos Keeling Islands")
    meta.update(latest_data_kind="web page modification", timezone="Indian/Cocos (UTC+06:30)",
                fares=fares, bus_and_holiday_notes=notes, download_url=pdf, warnings=warnings,
                paging_complete=True, total_rows=len(rows) + len(skipped), returned_rows=len(selected),
                partial=bool(skipped), skipped_count=len(skipped), skipped_rows=skipped)
    if not selected:
        unread = any(day in item for item in skipped)
        message = f"Unreadable web rows for {day}" if unread else f"No web rows listed for {day}"
        return error_envelope(6 if unread else 2, f"{message}. Service unknown. Check the PDF {pdf}", meta)
    return result_envelope(selected, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", choices=DAYS, type=str.title, help="weekday in local time")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000, same_page=True)
        return parse(page, args.day)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify timetable: {exc}", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(*m["warnings"], "PDF " + m["download_url"], *m["fares"], *m["bus_and_holiday_notes"], sep="\n")
        print(m["returned_rows"], "of", m["total_rows"], "weekly rows •", m["timezone"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped_rows"]))
        for row in data["results"]:
            print(row["table"], row["origin"] + " to " + row["destination"],
                  ", ".join(row["departures"]), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
