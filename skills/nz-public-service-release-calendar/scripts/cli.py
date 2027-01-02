#!/usr/bin/env python3
"""When the Public Service Commission plans to publish its next statistics."""
from __future__ import annotations

import calendar
import html
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skillbase as base  # noqa: E402
import empty_page  # noqa: E402

HOSTS = {"www.publicservice.govt.nz"}
PAGE = "https://www.publicservice.govt.nz/data/data-releases-calendar"
PUBLISHER = "Public Service Commission Te Kawa Mataaho"
LICENCE = "CC BY 4.0"
MONTHS = {name.casefold(): number for number, name in enumerate(calendar.month_name) if name}
DAYS = [name.casefold() for name in calendar.day_name]
NOTE = "The Commission calls every date provisional. It gives no time of day. A release covers an earlier period, named in its title."


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    command = commands.add_parser("next", help="releases still to come, soonest first")
    command.add_argument("words", nargs="*", help="only releases whose title has these words, such as 'oia' or 'workforce'")
    command = commands.add_parser("list", help="every release on the calendar, past dates included")
    command.add_argument("words", nargs="*", help="only releases whose title has these words")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def words(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain))


def span(heading: str) -> list[tuple[int, int]]:
    """The (year, month) pairs a heading covers: 'January 2027 – June 2027', 'July – December 2027', 'July 2026 to January 2027'."""
    found = re.search(r"\b([A-Z][a-z]+)\s*(20\d\d)?\s*(?:–|—|-|to|and)\s*([A-Z][a-z]+)\s*(20\d\d)", heading)
    if not found or found[1].casefold() not in MONTHS or found[3].casefold() not in MONTHS:
        return []
    first, last, end = MONTHS[found[1].casefold()], MONTHS[found[3].casefold()], int(found[4])
    begin = int(found[2]) if found[2] else end - (first > last)
    count = (end - begin) * 12 + last - first + 1
    return [(begin + (first - 1 + n) // 12, (first - 1 + n) % 12 + 1) for n in range(count)] if 0 < count <= 24 else []


def release_day(text: str, months: list[tuple[int, int]]) -> tuple[str | None, str | None]:
    """(ISO date, why there is none). The page prints 'Thursday 28 January'; the year comes from the heading, checked by the weekday."""
    found = re.fullmatch(r"(?:([A-Za-z]+),? )?(\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+)(?: (20\d\d))?", text)
    if not found or found[3].casefold() not in MONTHS or (found[1] and found[1].casefold() not in DAYS):
        return None, "the calendar gives no exact day"
    month = MONTHS[found[3].casefold()]
    fits = [year for year, number in months if number == month and (not found[4] or year == int(found[4]))]
    if not fits:
        return None, "the printed date falls outside the calendar heading"
    days = []
    for year in fits:
        try:
            day = date(year, month, int(found[2]))
        except ValueError:
            continue
        if not found[1] or DAYS[day.weekday()] == found[1].casefold():
            days.append(day)
    return (days[0].isoformat(), None) if len(days) == 1 else (None, "the weekday and the date do not agree")


def releases(page: str) -> tuple[list[dict], list[dict], str | None]:
    """(releases, unreadable rows, the page's own date)."""
    empty_page.whole_list(page)
    rows, skipped, tables = [], [], 0
    heading = ""
    for piece in re.finditer(r"<h[2-4][^>]*>(.*?)</h[2-4]>|<table.*?</table>", page, re.S):
        if piece[1] is not None:
            heading = words(piece[1])
            continue
        cells = [[words(cell) for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)] for row in re.findall(r"<tr.*?</tr>", piece[0], re.S)]
        if not cells or [fold(c) for c in cells[0]] != ["release month", "data releases", "provisional publication date"]:
            continue
        months = span(heading)
        if not months:
            raise base.SourceChanged(f"the calendar's heading no longer says which months and year it covers: {heading!r}")
        tables += 1
        for row in cells[1:]:
            if len(row) != 3 or not row[1]:
                if any(row):
                    skipped.append({"row": " | ".join(row), "reason": "no release title or date column"})
                continue
            day, why = release_day(row[2], months)
            rows.append({"release": row[1], "date": day, "date_as_printed": row[2] or None, "provisional": True, **({"date_problem": why} if why else {})})
    if not tables:
        raise base.SourceChanged("the page no longer has the calendar table")
    if not rows:
        raise base.SourceChanged("the calendar table has no releases that can be read")
    stamp = re.search(r'<div class="meta">\s*(\d{1,2} [A-Z][a-z]+ 20\d\d)\s*</div>', page)
    return rows, skipped, datetime.strptime(stamp[1], "%d %B %Y").date().isoformat() if stamp else None


def answer(args):
    wanted = fold(" ".join(args.words)).split()
    if args.words and not wanted:
        raise base.InputError("give words from a release title")
    rows, skipped, dated = releases(base.get_text(PAGE, HOSTS))
    meta = {**base.provenance(PAGE, PUBLISHER, licence=LICENCE, latest_data=dated), "page_updated": dated, "note": NOTE}
    today = base.nztime.now().date().isoformat()
    last = max((row["date"] for row in rows if row["date"]), default=None)
    meta["calendar_ends"] = last
    if wanted:
        titles = list(dict.fromkeys(row["release"] for row in rows))
        rows = [row for row in rows if all(any(have.startswith(word.rstrip("s") or word) for have in fold(row["release"]).split()) for word in wanted)]
        if not rows:
            meta["no_match"] = f"No release on the calendar has those words. It lists: {'; '.join(titles)}"
    if args.command == "next":
        found = len(rows)
        rows = [row for row in rows if row["date"] is None or row["date"] >= today]
        if found and not rows:
            meta["none_to_come"] = f"The calendar's dates for this have passed. It runs to {last} and has not been extended yet."
    rows.sort(key=lambda row: row["date"] or "9999")
    return rows, base.mark_partial(meta, skipped)


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"next": answer, "list": answer}, source_url=PAGE, publisher=PUBLISHER, licence=LICENCE, title="release")


if __name__ == "__main__":
    raise SystemExit(main())
