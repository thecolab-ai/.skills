#!/usr/bin/env python3
"""Read NSW public school student dates, development days and holidays."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://education.nsw.gov.au/schooling/calendars"
FUTURE = ROOT + "/future-and-past-nsw-term-and-vacation-dates"
OWNER = "NSW Department of Education"
LICENCE = "CC BY 4.0, © State of New South Wales (Department of Education), 2023"
DIVISIONS = ("eastern", "western")
HEADINGS = ["First to last days for students", "School development days", "School holidays"]
NOTE = ("Standard NSW public school dates. Individual schools, especially near Victoria "
        "and Queensland, may vary. Development days can change.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def division_name(value):
    return plain(value).removesuffix(" division")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def day(raw, year):
    value = raw.removesuffix(f" {year}")
    stamp = datetime.strptime(f"{value} {year}", "%A %d %B %Y").date()
    if stamp.strftime("%A") != value.split()[0]:
        raise ValueError(f"weekday mismatch for {raw}")
    return stamp.isoformat()


def periods(block, labels, year, holidays=False, staff=False):
    items = re.findall(r"<li>(.*?)</li>", block, re.S)
    if len(items) != len(labels) or block.count("<li") != len(items):
        raise ValueError("unexpected number of calendar rows")
    result = []
    for i, (item, expected) in enumerate(zip(items, labels)):
        text = html.unescape(re.sub(r"</?strong>", "", item)).replace("−", "–")
        name, raw = text.split(": ")
        if name != expected:
            raise ValueError(f"expected {expected}")
        parts = re.split(r" (to|and) ", raw)
        if len(parts) != 3 and not (staff and len(parts) == 1):
            raise ValueError("expected date range")
        if not staff and parts[1] != "to":
            raise ValueError("unexpected date connector")
        start = day(parts[0], year - int(holidays and i == 0))
        end = day(parts[-1], year + int(holidays and i == 4))
        if (len(parts) == 3 and end <= start) or (result and result[-1]["end"] >= start):
            raise ValueError("out of order or overlapping dates")
        result.append(dict(label=name, start=start, end=end, source_text=raw))
    return result


def annual_division(groups, year, division):
    terms = [f"Term {n}" for n in range(1, 5)]
    seasons = [f"Summer {year-1}–{year%100:02d}", "Autumn", "Winter", "Spring",
               f"Summer {year}–{(year+1)%100:02d}"]
    students = periods(groups[0][1], terms, year)
    staff = periods(groups[1][1], terms, year, staff=True)
    holidays = periods(groups[2][1], seasons, year, holidays=True)
    for i, (term, dev) in enumerate(zip(students, staff)):
        if not (holidays[i]["end"] < min(term["start"], dev["start"])
                and max(term["end"], dev["end"]) < holidays[i + 1]["start"]
                and (dev["end"] < term["start"] or dev["start"] > term["end"])):
            raise ValueError("conflicting student, staff or holiday dates")
    return dict(division=division, student_terms=students, development_days=staff, holidays=holidays)


def future_lists(page, year):
    heading = f"<span>{year} NSW term dates and school holidays</span>"
    if page.count("<h1>Future and past NSW term dates and school holidays</h1>") != 1:
        raise ValueError("unexpected multi-year calendar")
    _, future = page.split("<h2>Future calendars</h2>")
    future, _ = future.split("<h2>Past calendars</h2>")
    _, section = future.split(heading)
    section = section.split("<h3", 1)[0]
    block, = re.findall(r"<ul>(.*?)</ul>", section, re.S)
    items = re.findall(r"<li>(.*?)</li>", block, re.S)
    if len(items) != 10 or block.count("<li") != 10 or section.count("<ul") != 1:
        raise ValueError("changed future term list")
    return items


def future_division(items, year, division):
    # The summary gives term boundaries, which can include non-attendance days.
    side = division.title()
    labels = [f"Term 1 ({side})", "Autumn school holidays", "Term 2", "Winter school holidays",
              "Term 3", "Spring school holidays", "Term 4", f"Summer school holidays ({side})"]
    index = DIVISIONS.index(division)
    dates = []
    for expected, item in zip(labels, [items[index], *items[2:8], items[8 + index]]):
        label, raw = html.unescape(item).split(" – ")
        if label != expected:
            raise ValueError(f"expected {expected}")
        first, last = raw.split(" to ")
        start = day(first, year)
        end = day(last, year + int(label.startswith("Summer")))
        if end <= start or (dates and dates[-1]["end"] >= start):
            raise ValueError("overlapping or reversed term or holiday")
        dates.append(dict(label=label, start=start, end=end, source_text=raw))
    return dict(division=division, published_terms=dates[::2], holidays=dates[1::2],
                student_terms=[], development_days=[])


def parse(page, year, today, future=False):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page:
        raise ValueError("incomplete calendar comment")
    if re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?:\s|["'])|next(?=[\s>]))""", page, re.I):
        raise ValueError("Unexpected pagination in source page")
    if "</html>" not in page:
        raise ValueError("incomplete calendar page")
    if future:
        items = future_lists(page, year)
    elif page.count(f"<h1>{year} term dates</h1>") != 1 or "Victoria/Queensland borders" not in page:
        raise ValueError("wrong year or missing exception")
    stamp, = re.findall(r"<strong>Last updated:</strong> ([^<]+)</p>", page)
    updated = datetime.strptime(stamp, "%d-%b-%Y").date()
    if updated > today:
        raise ValueError("future calendar update")
    rows, skipped = [], []
    for division in DIVISIONS:
        if not future:
            section, = re.findall(rf"<h2>{division.title()} division</h2>(.*?)</div>", page, re.S)
            groups = re.findall(r"<h3>(.*?)</h3>\s*<ul>(.*?)</ul>", section, re.S)
            if [name for name, _ in groups] != HEADINGS or section.count("<ul") != 3:
                raise ValueError("changed calendar sections")
        try:
            row = future_division(items, year, division) if future else annual_division(groups, year, division)
            rows.append(row)
        except ValueError as exc:
            skipped.append(f"{division} division ({exc})")
    return rows, updated, skipped


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"education.nsw.gov.au"}, timeout=12, max_bytes=800_000)
    if final not in (url, url + "/"):
        raise ValueError("Unexpected school year redirect")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int)
    parser.add_argument("--division", type=division_name, choices=DIVISIONS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(ROOT, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if not 2000 <= args.year <= 2099:
            raise InvalidInput("expected a calendar year such as 2027")
        url = f"{ROOT}/{args.year}"
        meta = provenance(url, OWNER, licence=LICENCE)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        try:
            page = fetch(url)
        except nzfetch.FetchError as exc:
            if args.year not in range(2028, 2031) or not str(exc).startswith("HTTP 404 "):
                raise
            url = FUTURE
            meta = provenance(url, OWNER, licence=LICENCE)
            page = fetch(url)
        rows, updated, skipped = parse(page, args.year, today, future=url == FUTURE)
        selected = [r for r in rows if not args.division or r["division"] == args.division]
        stale = args.year < today.year or (today - updated).days > 365
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(school_year=args.year, time_zone="Australia/Sydney", total=len(DIVISIONS), returned=len(selected),
                    partial=bool(skipped) or url == FUTURE, skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, stale=stale, warning=("Past year or old update. " if stale else "") + NOTE)
        if url == FUTURE:
            meta["warning"] += (" Published terms may include staff days. Student attendance dates and "
                                "development days are unknown. Only holidays following each term are shown.")
        if skipped:
            meta["warning"] += " Unverified divisions omitted. See skipped."
        if not selected:
            return error_envelope(6, "Cannot verify the requested calendar. See skipped divisions.", meta)
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Sydney timezone unavailable", meta)
    except nzfetch.FetchError as exc:
        if url != FUTURE and str(exc).startswith(("HTTP 404 ", "HTTP 410 ")):
            return error_envelope(2, "No annual calendar at that URL. Dates unknown.", meta)
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "NSW calendar unavailable", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NSW calendar: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
