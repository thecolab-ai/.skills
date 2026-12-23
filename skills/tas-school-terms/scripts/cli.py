#!/usr/bin/env python3
"""Read Tasmanian government school terms and professional learning days."""
import argparse
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.decyp.tas.gov.au/learning/term-dates/"
OWNER = "Government of Tasmania, Department for Education, Children and Young People"
TERMS = ["Term 1", "Term 1 Holiday", "Term 2", "Term 2 Holiday", "Term 3", "Term 3 Holiday", "Term 4"]
NOTE = ("Published school calendar. Professional learning days can fall within terms. "
        "Missing days are unknown. Public holidays and individual school changes are not covered.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def calendar_date(value, year):
    return datetime.strptime(f"{value} {year}", "%d %B %Y").date()


def terms(section, year):
    headings = re.findall(r"<h3\b[^>]*>(.*?)</h3>", section, re.S)
    paragraphs = [text(s) for s in re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)]
    if list(map(text, headings)) != TERMS or len(paragraphs) < 9:
        raise ValueError("Incomplete term calendar")
    ranges = []
    previous = None
    for label, dates in zip(TERMS, paragraphs):
        start, end = [calendar_date(v, year) for v in re.split(r"\s+[–-]\s+", dates)]
        if (previous and start != previous + timedelta(days=1)) or end < start:
            raise ValueError("Gap or overlap in printed term dates")
        ranges.append(dict(label=label, start=start.isoformat(), end=end.isoformat()))
        previous = end
    college, teachers = paragraphs[7:9]
    if ("Colleges" not in college or "finishing dates" not in college
            or not all(f"Teachers in {k}" in teachers for k in ("schools", "colleges"))):
        raise ValueError("Missing college or teacher exceptions")
    return dict(year=year, periods=ranges, college_note=college, teacher_dates=teachers)


def learning(section, year):
    head, body = single(r"<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>", section)
    if text(head) != "Date School Years Region":
        raise ValueError("Changed professional learning columns")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not rows or len(rows) != body.count("<tr") or body.count("<td") != len(rows) * 3:
        raise ValueError("Missing professional learning dates")
    days = []
    for row in rows:
        day, years, region = map(text, re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S))
        weekday, date = day.split(", ")
        value = calendar_date(date, year)
        if weekday != value.strftime("%A") or not years or not region:
            raise ValueError("Inconsistent professional learning entry")
        days.append(dict(date=value.isoformat(), school_years=years, region=region))
    return days


def parse(page):
    if "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paged calendar")
    stamp = single(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if datetime.fromisoformat(stamp).tzinfo is None:
        raise ValueError("Missing page modification offset")
    calendars, events = {}, {}
    sections = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    for title, section in zip(sections[1::2], sections[2::2]):
        match = re.fullmatch(r"(\d{4}) (.+)", text(title))
        if not match:
            continue
        year, label = int(match[1]), match[2]
        if label == "School term dates for school and college students" and year not in calendars:
            calendars[year] = terms(section, year)
        elif label == "Professional learning days" and year not in events:
            events[year] = learning(section, year)
        elif "term" in label.lower() or "learning" in label.lower():
            if "PDF" not in label:
                raise ValueError("Unexpected school calendar heading")
    if (not calendars or not events or not events.keys() <= calendars.keys()
            or len(re.findall(r"<h3\b[^>]*>Term 1\s*</h3>", page)) != len(calendars)):
        raise ValueError("Missing calendar or professional learning section")
    return [dict(row, professional_learning_days=events.get(year)) for year, row in calendars.items()], stamp


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="published school year")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE, allowed_hosts={"www.decyp.tas.gov.au"}, timeout=12, max_bytes=500_000)
        rows, stamp = parse(page)
        years = [r["year"] for r in rows]
        if args.year is not None:
            rows = [r for r in rows if r["year"] == args.year]
            if not rows:
                raise InputError(f"Year not listed. Published years: {years}")
        meta = provenance(SOURCE, OWNER, licence="CC BY 4.0", latest_data=stamp)
        meta.update(timezone="Australia/Hobart", years=years, listed=len(years), returned=len(rows),
                    paging_complete=True, warning=NOTE)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified school calendar: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, meta["retrieved_at"], "| CC BY 4.0 | Australia/Hobart")
            print(SOURCE, "modified", stamp)
            print(NOTE)
            for row in rows:
                print(row["year"])
                for p in row["periods"]:
                    print(f"{p['label']} | {p['start']} to {p['end']}")
                print(row["college_note"], row["teacher_dates"], sep="\n")
                print("Professional learning days")
                if not row["professional_learning_days"]:
                    print("Unknown for this year")
                for day in row["professional_learning_days"] or []:
                    print(day["date"], day["school_years"], day["region"], sep=" | ")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
