#!/usr/bin/env python3
"""Read NZQA's 2027 school portfolio and report submission dates."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www2.nzqa.govt.nz"
URL = f"https://{HOST}/ncea/exam-timetable-and-key-assessment-dates/exam-timetable/"
OWNER = "New Zealand Qualifications Authority"
HEADING = "Final 2027 dates for submitting portfolios and reports to NZQA"
LEVELS = {"1": "Level 1", "2": "Level 2", "3": "Level 3", "scholarship": "Scholarship"}
NOTICE = ("Final school submissions to NZQA, local NZ dates. Students' internal deadlines and cutoff times unknown. "
          "The page introduction can refer to a different year. Only the 2027 portfolio table is used. "
          "No update date given. Dates may change.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def parse(page):
    if "</html>" not in page or re.search(r'rel="next"|>Load more<', page, re.I):
        raise ValueError("Incomplete timetable")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    section, = [b for h, b in zip(parts[1::2], parts[2::2]) if clean(h) == HEADING]
    if ("Schools must submit materials to NZQA by these final dates." not in clean(section)
            or section.count('role="table"') != 1):
        raise ValueError("Changed school submission scope")
    parts = re.split(r'<div [^>]*role="row" aria-rowindex="(\d+)">', section)
    headings = [clean(x) for x in re.findall(r'role="columnheader">(.*?)</div>', parts[2], re.S)]
    if (headings != ["Date", *LEVELS.values()] or parts[1] != "1"
            or section.count('role="row"') != len(parts[1::2])):
        raise ValueError("Unexpected school submission columns")
    results = []
    seen = set()
    for expected, (index, row) in enumerate(zip(parts[3::2], parts[4::2]), 2):
        cells = re.split(r'<div class="([^"]*)" role="cell">', row)
        if int(index) != expected or len(cells) != 11 or row.count('role="cell"') != 5:
            raise ValueError("Missing or shifted timetable cells")
        label = clean(cells[2])
        stamp = datetime.strptime(label + " 2027", "%A %d %B %Y").date()
        if stamp.strftime("%A") != label.split()[0]:
            raise ValueError("Weekday does not match the section year")
        for level, classes, body in zip(LEVELS.values(), cells[3::2], cells[4::2]):
            pairs = re.findall(r'sr-hide-desktop">([^<]+)</span>\s*([^<]+)</span>', body)
            if (bool(pairs) == ("--no-items" in classes) or len(pairs) != body.count("__exam-list-cell-item")
                    or clean(body) != " ".join(clean(x) + " " + clean(y) for x, y in pairs)):
                raise ValueError("Unrecognised subject layout")
            for marker, raw in pairs:
                subject = clean(raw)
                if clean(marker) != level or not subject or (level, subject) in seen:
                    raise ValueError("Ambiguous subject or level")
                seen.add((level, subject))
                results.append(dict(level=level, subject=subject, school_deadline=stamp.isoformat(),
                                    published_day=label))
    if len(parts[3::2]) != 2 or {r["level"] for r in results} != set(LEVELS.values()):
        raise ValueError("Incomplete 2027 subject list")
    return results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--subject", help="part of subject label")
    parser.add_argument("--level", choices=LEVELS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = (args.subject or "").strip().casefold()
        if args.subject is not None and not term:
            raise Invalid("Supply a non-empty subject")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
        rows = parse(page)
        selected = [r for r in rows if term in r["subject"].casefold()
                    and (not args.level or r["level"] == LEVELS[args.level])]
        if not selected:
            raise Invalid("No matching portfolio or report entry. Other assessment dates unknown.")
        today = datetime.now(NZ).date().isoformat()
        for row in selected:
            row["date_passed"] = row["school_deadline"] < today
        meta = provenance(URL, OWNER, licence="© NZQA. Commercial use requires permission.", latest_data="2027")
        meta.update(section=HEADING, listed=len(rows), returned=len(selected), total=len(selected),
                    paging_complete=True, notice=NOTICE, timezone="Pacific/Auckland")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Could not verify the 2027 table ({exc}). Check NZQA.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(HEADING, meta["total"], "of", meta["listed"], "entries")
        print(NOTICE)
        for row in data["results"]:
            print(row["level"], row["subject"], row["school_deadline"], "(past)" if row["date_passed"] else "")
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
