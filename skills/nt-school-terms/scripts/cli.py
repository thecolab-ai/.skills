#!/usr/bin/env python3
"""Read the NT Government school term table for one year."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://nt.gov.au/learning/primary-and-secondary-students/school-term-dates-in-nt"
OWNER = "Northern Territory Government"
LICENCE = "NT Government copyright. Fair dealing exceptions. No general reuse grant."
ACST = timezone(timedelta(hours=9, minutes=30))
NOTE = ("Most NT government schools only. Gunbalanya School has a separate flexible calendar. "
        "Non-government dates, holidays and individual closures unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def day(text, year):
    value = datetime.strptime(f"{text} {year}", "%A %d %B %Y").date()
    if value.strftime("%A") != text.split()[0]:
        raise ValueError(f"weekday mismatch for {text} {year}")
    return value.isoformat()


def pair(text, year, first, second):
    matched = re.fullmatch(rf"{first} - (.+) {second} - (.+)", text)
    if not matched:
        raise ValueError("missing or changed student and teacher labels")
    return day(matched[1], year), day(matched[2], year)


def calendar_rows(table, year):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if (len(rows) != 5 or table.count("<tr") != 5 or
            [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != ["Term", "Start", "Finish"]):
        raise ValueError("expected four terms with start and finish")
    results = []
    for i, row in enumerate(rows[1:], 1):
        cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.S)
        if len(cells) != 3 or clean(cells[0]) != f"Term {i}":
            raise ValueError("unexpected term number or cells")
        teacher, student = pair(clean(cells[1]), year, "Teachers", "Students")
        finish = clean(cells[2])
        if i == 4:
            student_end, teacher_end = pair(finish, year, "Students", "Teachers")
        else:
            student_end = teacher_end = day(finish, year)
        if (not teacher <= student < student_end <= teacher_end
                or (results and teacher <= results[-1]["teacher_finish"])):
            raise ValueError("inconsistent term sequence")
        results.append(dict(term=i, student_start=student, teacher_start=teacher,
                            student_finish=student_end, teacher_finish=teacher_end))
    return results


def parse(page, year, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    dates = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    if len(dates) != 1:
        raise ValueError("ambiguous page date")
    modified = datetime.strptime(dates[0], "%Y-%m-%d %H:%M:%S").date()
    if modified > today:
        raise ValueError("future page date")
    tables = re.findall(r"<p>Below are the school term dates for (\d{4})\.</p>\s*<p>([^<]*)</p>\s*"
                        r"<table\b[^>]*>(.*?)</table>", page, re.S)
    years = [int(y) for y, _, _ in tables]
    if (not years or len(set(years)) != len(years) or len(tables) != page.count("<table")
            or len(tables) != page.count("</table>")):
        raise ValueError("missing or ambiguous year tables")
    if year not in years:
        raise InvalidInput(f"No table for {year}. Published years {sorted(years)}")
    _, exception, table = tables[years.index(year)]
    if not exception.startswith("Gunbalanya School operates on a flexible school year,"):
        raise ValueError("school exceptions changed")
    results = calendar_rows(table, year)
    special = re.findall(rf'<a href="(https://nt\.gov\.au/__data/assets/pdf_file/[0-9/]+/{year}-'
                         rf'calendar-for-gunbalanya-independent-public-school\.pdf)">{year} calendar for Gunbalanya', page)
    if len(special) > 1:
        raise ValueError("ambiguous Gunbalanya calendar")
    stale = (today - modified).days > 365 or max(years) < today.year
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified.isoformat())
    meta.update(school_year=year, total=4, returned=4, complete=True, timezone="Australia/Darwin",
                latest_data_kind="page modification date", gunbalanya_pdf=special[0] if special else None,
                stale=stale, warning=("Page may be stale. " if stale else "") + NOTE)
    return result_envelope(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if not 1000 <= args.year <= 9999:
            raise InvalidInput("supply a four-digit year")
        page = nzfetch.fetch_text(URL, allowed_hosts={"nt.gov.au"}, timeout=12, max_bytes=1_000_000)
        return parse(page, args.year, datetime.now(ACST).date())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NT school calendar: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["warning"])
        print("Gunbalanya PDF", meta["gunbalanya_pdf"] or "unknown")
        for r in data["results"]:
            print(f"Term {r['term']} · students {r['student_start']} to {r['student_finish']}"
                  f" · teachers {r['teacher_start']} to {r['teacher_finish']}")
        print(f"{OWNER} · ACST · modified {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(URL, LICENCE, sep="\n")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
