#!/usr/bin/env python3
"""Look up the 2026–27 ESNZ eventing table."""
import argparse
import calendar
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Equestrian Sports New Zealand"
TABLE = "https://www.nzequestrian.org.nz/disciplines/eventing/competition/calendar/"
NOTE = ("2026–27 eventing table only. Month is the printed heading. Day labels may be "
        "ambiguous or cross months. Calendar update time and actual event status unknown. "
        "Preserve cancellation and postponement notes. Schedule links unverified.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    value = re.sub(r"\bqe ii\b", "qeii", plain(text))
    value = re.sub(r"\bhorse feeds\b", "horsefeeds", value)
    return " ".join(re.sub(r"\band\b", "&", value).replace("&", " & ").split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fetch_page():
    raw, _, final = nzfetch.fetch_bytes(TABLE, allowed_hosts=["www.nzequestrian.org.nz"],
                                        timeout=14, max_bytes=800000, expect_json=False)
    if final.split("#", 1)[0].removesuffix("/") != TABLE.removesuffix("/"):
        raise ValueError("Source redirected to a different listing")
    return raw.decode("utf-8")


def printable_url(page):
    match = re.search(r'printable PDF version[^<]*<a href="(https://www\.nzequestrian\.org\.nz/'
                      r'wp-content/uploads/[\w.-]+\.pdf)"', page, re.I)
    return match[1] if match else None


def parse(page):
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    if ("</html>" not in page or "\ufffd" in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
            or page.count("<table") != 1 or "Eventing Calendar 2026 - 2027 Season" not in page):
        raise ValueError("Incomplete, paged or changed 2026–27 calendar")
    table, = re.findall(r"<table\b[^>]*>\s*<tbody>(.*?)</tbody>\s*</table>", page, re.S)
    blocks = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if (len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>")
            or re.search(r"rowspan\s*=", table, re.I)):
        raise ValueError("Changed table rows or formatting")
    year = month = None
    months = []
    rows = []
    skipped = []
    for index, block in enumerate(blocks, 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
        values = list(map(clean, cells))
        # Only recover individual event rows. A broken heading can misdate an entire month.
        day = values[0] if values else ""
        heading = day in calendar.month_name[1:] or (
            not day and len(values) >= 3 and values[2] in ("2026", "2027"))
        if month and not heading and (re.match(r"\d", day) or sum(bool(v) for v in values) >= 2):
            try:
                rows.append(event(block, cells, values, month))
            except ValueError as exc:
                label = " ".join(values[:3])
                skipped.append(f"row {index} {month} {label} ({exc})")
            continue
        check_cells(block, cells)
        day, area, venue, kind, levels, note = values
        if not any((day, area, venue, kind, levels, note)):
            continue
        if not any((day, area, kind, levels, note)) and venue in ("2026", "2027"):
            if venue != ("2027" if year == "2026" else "2026") or year == "2027":
                raise ValueError("Unexpected season years")
            year, month = venue, None
            continue
        if not any((area, venue, kind, levels, note)) and day in calendar.month_name[1:] and year:
            month = f"{year}-{list(calendar.month_name).index(day):02d}"
            months.append(month)
            continue
        raise ValueError("Unrecognised calendar heading or row")
    expected = [f"2026-{m:02d}" for m in range(5, 13)] + [f"2027-{m:02d}" for m in range(1, 6)]
    if months != expected or re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S).strip():
        raise ValueError("Missing or unexpected month in May 2026–May 2027 season")
    if re.search(r"unable to load|service unavailable|down for maintenance|[?&]page=", page, re.I):
        raise ValueError("Unverified calendar")
    populated = {r["month_heading"] for r in rows}
    return rows, [m for m in months if m not in populated], skipped, printable_url(page)


def check_cells(block, cells):
    if (len(cells) != 6 or block.count("<td") != 6 or block.count("</td>") != 6
            or re.search(r"<(?:del|s|strike|img)\b|line-through|colspan\s*=", block, re.I)):
        raise ValueError("Changed cells or formatting")


def event(block, cells, values, month):
    check_cells(block, cells)
    day, area, venue, kind, levels, note = values
    if not area or not venue or not re.fullmatch(r"\d{1,2}(?:(?:-| & | or )\d{1,2}(?:/\d{1,2})?)?", day):
        raise ValueError("Unrecognised month, event or day label")
    links = re.findall(r'href="([^"]+)"', cells[1])
    if (len(links) != block.count("<a ") or len(links) > 1 or
            (links and not re.fullmatch(r"https://www\.nzequestrian\.org\.nz/wp-content/uploads/[\w.-]+", links[0]))):
        raise ValueError("Unrecognised schedule link")
    warning = None
    if not re.fullmatch(r"\d{1,2}(-\d{1,2})?", day):
        warning = "Nonstandard day label. Exact dates unknown."
    else:
        days = list(map(int, day.split("-")))
        last = calendar.monthrange(int(month[:4]), int(month[-2:]))[1]
        if days[0] > days[-1] or not 1 <= days[0] <= days[-1] <= last:
            warning = "Day label does not fit the printed month. Exact dates unknown."
    return dict(month_heading=month, day_label=day, area_event=area, venue_label=venue,
                format=kind or None, levels=levels or None, note=note or None,
                date_warning=warning, schedule_url=links[0] if links else None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="Printed calendar month heading YYYY-MM")
    parser.add_argument("--search", help="Part of an area, venue, format, level or note")
    parser.add_argument("--json", action="store_true")
    url = TABLE
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"2026-(?:0[5-9]|1[0-2])|2027-0[1-5]", args.month):
            raise Invalid("Choose a printed month from 2026-05 to 2027-05")
        if args.search is not None and not fold(args.search):
            raise Invalid("Supply nonblank search text")
        listed, empty, skipped, printable = parse(fetch_page())
        literal, term = plain(args.search), fold(args.search)
        keys = ("area_event", "venue_label", "format", "levels", "note")
        rows = [r for r in listed if (not args.month or r["month_heading"] == args.month)
                and any(literal in plain(r[k]) or term in fold(r[k]) for k in keys)]
        warning = NOTE
        if skipped:
            warning += f" Skipped {len(skipped)}: " + ", ".join(skipped)
            if not rows:
                raise ValueError("Cannot verify filtered events. " + warning)
        if not rows:
            if listed and args.month not in empty:
                if args.month is None and empty:
                    raise ValueError("Cannot verify events under blank month headings")
                raise Invalid("No matching records in the 2026–27 eventing table")
            warning += " No events listed. Event status unknown."
        if empty:
            warning += " No verifiable rows for " + ", ".join(empty) + ". Event status unknown."
        if datetime.now(NZ).strftime("%Y-%m") > "2027-05":
            warning = "Historical season. " + warning
        meta = provenance(url, OWNER, latest_data=listed[-1]["month_heading"] if listed else None)
        meta.update(listed=len(listed) + len(skipped), returned=len(rows), paging_complete=True,
                    skipped=len(skipped), printable_url=printable,
                    partial=True, warning=warning, time_zone="Pacific/Auckland")
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify eventing calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | Pacific/Auckland")
        print(warning)
        if meta["printable_url"]:
            print("Printable calendar (link only)", meta["printable_url"])
        for r in rows:
            print("Month heading", r["month_heading"], "| day label", r["day_label"], "|", r["note"] or "No note")
            print(r["area_event"], r["venue_label"], r["format"] or "Format unknown",
                  r["levels"] or "Levels unknown", r["schedule_url"] or "No schedule link", sep=" | ")
            if r["date_warning"]:
                print(r["date_warning"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
