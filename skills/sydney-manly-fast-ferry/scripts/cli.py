#!/usr/bin/env python3
"""Read departure grids for Sydney's Manly Fast Ferry."""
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

OWNER = "Manly Fast Ferry"
URL = "https://www.myfastferry.com.au/manly-circular-quay/"
NOTICE = "https://www.myfastferry.com.au/2026/12/11/summer-timetable-changes/"
PORTS = {"manly": "Manly Wharf 2", "circular-quay": "Circular Quay Wharf 2"}
DAYS = {"weekday": "Weekdays", "weekend": "Weekends & Public Holidays"}
WARNING = ("Separate departure patterns, Sydney local time (AEST/AEDT). Page revision unknown. "
           "Specific date applicability, service changes and live operation unconfirmed.")
CONFLICT = ("Summer end date disputed. The 11 December 2026 notice said Friday 8 January. "
            "The route page says late January 2027. Changeover date unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def grid(table, days):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete departure grid")
    departures = []
    width = None
    for i, row in enumerate(rows):
        cols = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if not cols or len(cols) != row.count("<td") or len(cols) != row.count("</td>"):
            raise ValueError("Incomplete hour row")
        if i == 0:
            if len(cols) != 2 or cols[1] != days or cols[0] not in ("Times 6am-9pm", "Times 6am-8pm"):
                raise ValueError("Changed day or time header")
            if len(rows) != (17 if cols[0].endswith("9pm") else 16):
                raise ValueError("Missing or extra hour")
            continue
        if width is None:
            width = len(cols)
        if len(cols) != width or width < 2 or cols[0] != str(i + 5):
            raise ValueError("Mismatched hour columns")
        for minute in cols[1:]:
            if minute:
                if not re.fullmatch(r"[0-5][0-9]", minute):
                    raise ValueError("Changed departure minute or marker")
                departures.append(f"{i+5:02}:{minute}")
    if not departures or departures != sorted(set(departures)):
        raise ValueError("Empty, duplicate or unordered timetable")
    return departures


def parse(page, location, days, today):
    empty_page.no_next_page(page)
    if ("</html>" not in page or "\ufffd" in page
            or page.count(">Timetable<span") != 1 or page.count(">Fares Info<span") != 1):
        raise ValueError("Missing or incomplete timetable page")
    body = page.split(">Timetable<span")[1].split(">Fares Info<span")[0]
    sections = body.split(">Summer Timetable<span")
    if len(sections) > 2 or page.count('id="timetable"') != 4*len(sections):
        raise ValueError("Unexpected seasonal grids")
    results = []
    for i, section in enumerate(sections):
        prefix = ""
        period = None
        start = end = None
        if i:
            period, = re.findall(r"<p>(From [^<]+)</p>", section)
            match = re.fullmatch(r"From (\d{1,2} \w+ \d{4}) to late (\w+ \d{4})", period)
            if not match:
                raise ValueError("Changed summer dates")
            start = datetime.strptime(match[1], "%d %B %Y").date()
            end = datetime.strptime(match[2], "%B %Y").date()
            if end < start:
                raise ValueError("Invalid summer range")
            prefix = "From " + start.strftime("%d %b %Y").lstrip("0") + ": "
        parts = re.split(r'<span class="gdlr-core-head" >([^<]+) Departure Times</span>', section)
        if parts[1::2] != [prefix + port for port in PORTS.values()]:
            raise ValueError("Missing or changed wharf heading")
        for port, block in zip(PORTS.values(), parts[2::2], strict=True):
            tables = re.findall(r'<table id="timetable"[^>]*>(.*?)</table>', block, re.S)
            if len(tables) != 2 or block.count("<table") != 2 or block.count("</table>") != 2:
                raise ValueError("Changed weekday or weekend tables")
            for day, table in zip(DAYS.values(), tables, strict=True):
                times = grid(table, day)
                if location == port and day == days:
                    results.append(dict(departure_wharf=port, days=day, schedule="summer" if i else "regular",
                                        printed_period=period, starts=start.isoformat() if start else None,
                                        past_end_month=today.strftime("%Y-%m") > end.strftime("%Y-%m") if end else None,
                                        departures=times, count=len(times)))
    return results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("wharf", choices=PORTS, metavar="WHARF", help="manly or circular-quay")
    parser.add_argument("days", choices=DAYS, metavar="DAYS", help="weekday or weekend, weekend includes public holidays")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.myfastferry.com.au"}, timeout=14, max_bytes=600_000, same_page=True)
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        rows = parse(page, PORTS[args.wharf], DAYS[args.days], now.date())
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify ferry grids: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Missing Australia/Sydney time zone"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        meta = provenance(URL, OWNER, retrieved_at=now.isoformat())
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, zone="Australia/Sydney",
                    warning=WARNING, page_updated=None)
        if rows[-1]["printed_period"] == "From 14 December 2026 to late January 2027":
            meta.update(period_conflict=CONFLICT, notice_url=NOTICE)
        data = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | all {len(rows)} matching grids")
        print(WARNING)
        if "period_conflict" in meta:
            print(CONFLICT, NOTICE)
        for row in rows:
            print(row["departure_wharf"], row["days"], row["schedule"], row["printed_period"] or "dates unknown",
                  "past end month" if row["past_end_month"] else "", row["count"], "departures")
            print(" ".join(row["departures"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
