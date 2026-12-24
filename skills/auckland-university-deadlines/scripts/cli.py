#!/usr/bin/env python3
"""Read University of Auckland undergraduate application closing dates."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.auckland.ac.nz"
URL = "https://www.auckland.ac.nz/en/study/applications-and-admissions/how-to-apply/undergraduate-application-closing-dates.html"
OWNER = "University of Auckland"
LICENCE = "© University of Auckland. Restricted use. See source copyright terms."
NOTICE = ("Page update unknown. Dates may be outdated. NZ calendar dates, cutoff time unknown. "
          "Application only. Check applicant-specific rows. Semester Two availability is programme-specific. "
          "Special admission also has a 1 December deadline. Late consideration is conditional.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def intake(table, semester, year):
    entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not entries or len(entries) != table.count("<tr") or len(entries) != table.count("</tr>"):
        raise ValueError("Incomplete programme table")
    header = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", entries[0], re.S)]
    if header != ["Programme of study", "Application closing date"]:
        raise ValueError("Changed application date columns")
    results = []
    section = None
    for entry in entries[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", entry, re.S)
        if entry.count("<td") != 2 or len(cells) != 2:
            raise ValueError("Incomplete closing date row")
        name, raw = map(clean, cells)
        if not name:
            raise ValueError("Missing programme")
        if not raw and re.fullmatch(r"<b>[^<]+</b>", cells[0].strip()):
            if section and (not results or results[-1]["section"] != section):
                raise ValueError("Empty programme section")
            section = name
            continue
        closing = datetime.strptime(raw, "%d %B %Y").date()
        if closing.year not in (year - 1, year):
            raise ValueError("Check closing year")
        results.append(dict(year=year, semester=semester, section=section, programme=name,
                            closing_date=closing.isoformat(), past_date=closing < datetime.now(NZ).date()))
    if (not results or results[-1]["section"] != section
            or len({r["programme"] for r in results}) != len(results)):
        raise ValueError("Missing or repeated programme")
    return results


def parse(page):
    required = ("Undergraduate application closing dates", "no later than 1 December",
                "if places are available", "Not all undergraduate programmes", "</html>")
    if any(text not in page for text in required) or 'rel="next"' in page:
        raise ValueError("Incomplete page or changed application conditions")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    rows, seen = [], set()
    for title, block in zip(parts[1::2], parts[2::2]):
        match = re.fullmatch(r"Semester (One|Two) (\d{4}) application closing dates", clean(title))
        if not match:
            continue
        key = (1 if match[1] == "One" else 2, int(match[2]))
        if key in seen:
            raise ValueError("Ambiguous intake")
        seen.add(key)
        table, = re.findall(r"<table\b[^>]*>(.*?)</table>", block, re.S)
        rows.extend(intake(table, *key))
    if not rows or len(seen) != page.count("<table") or len(seen) != page.count("</table>"):
        raise ValueError("Check intake headings")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="intake year")
    parser.add_argument("--semester", type=int, choices=[1, 2])
    parser.add_argument("--programme", help="part of published programme or applicant wording")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold((args.programme or "").strip())
        if args.programme is not None and not term:
            raise Invalid("Supply non-empty programme text")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=3000000)
        rows = parse(page)
        selected = [r for r in rows if args.year in (None, r["year"]) and args.semester in (None, r["semester"])
                    and term in fold(r["programme"])]
        if not selected:
            raise Invalid("No matching published labels. Omit filters to see general dates and available intakes.")
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(page_updated=None, listed=len(rows), returned=len(selected), total=len(selected),
                    paging_complete=True, notice=NOTICE)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify application dates ({exc}). Check the University page.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["total"], "of", meta["listed"], "dates")
        print(NOTICE)
        for row in data["results"]:
            print(row["year"], "semester", row["semester"], "|", row["programme"], "|",
                  row["closing_date"], "(past date)" if row["past_date"] else "")
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
