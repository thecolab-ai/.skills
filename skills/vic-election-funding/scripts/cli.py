#!/usr/bin/env python3
"""Read Victorian Electoral Commission indexation tables for one financial year."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.vec.vic.gov.au/candidates-and-parties/political-donations/indexation"
OWNER = "Victorian Electoral Commission"
LICENCE = "© Victorian Electoral Commission. CC BY 4.0 with exceptions."
SCHEDULES = ["Indexation", "Values prior to Part 12 of the Electoral Act being invalidated",
             "Historical data 1 July 2018 - 30 June 2022"]
THRESHOLD = "Donation disclosure threshold"
ADMIN = "Administrative expenditure funding for independent elected members"
PARTY = "Administrative expenditure funding for registered political parties Capped at 45 members."
PUBLIC = "Public funding Per first preference vote"
POLICY = "Policy development funding"
CAPS = ["General donation cap from 15 April 2026 until 28 November 2026",
        "General donation cap from 29 November 2026 onwards",
        "'New entrant' general donation cap from 9 June 2026 until 28 November 2026",
        "'New entrant' general donation cap from 29 November 2026 onwards"]
DOLLARS = r"\$[1-9]\d{0,2}(?:,\d{3})*"
VOTE = r"\$[1-9]\d?(?:\.\d{2})?"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def fy(year):
    return f"{year}-{(year+1)%100:02d}"


def patterns(group):
    rules = {THRESHOLD: DOLLARS, ADMIN: DOLLARS,
             PARTY: DOLLARS + " for the first member " + DOLLARS + " for the 2nd " + DOLLARS + " for the 3rd to 45th",
             POLICY: VOTE + " per first preference vote or " + DOLLARS + r" \(whichever is more\)"}
    if group == 0:
        rules.update(dict.fromkeys(CAPS, DOLLARS))
    else:
        rules.update({"General donation cap": DOLLARS, "Small contributions": DOLLARS + " or less"})
    lower, upper = ("Legislative Assembly", "Legislative Council") if group == 2 else ("Lower house", "Upper house")
    rules[PUBLIC] = lower + " candidates: " + VOTE + " " + upper + " candidates: " + VOTE
    return rules


def ambiguous(row, tag, count):
    # A mixed header/data row can shift every amount into the wrong year.
    for prefix in ("<", "</"):
        if re.findall(prefix + r"(t[dh])\b", row, re.I) != [tag] * count:
            return True
    return bool(re.search(r"<(?:s|strike|del)\b|line-through|(?:col|row)span\s*=|"
                          r"\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden", row, re.I))


def extract(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("Indexation</h1>" not in page or "</html>" not in page
            or "All funding and disclosure values increase on 1 July each year." not in clean(page)
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Incomplete indexation page")
    stamp, = re.findall(r'<meta name="DCTERMS.modified" [^>]*content="([^"]+)"', page)
    modified = date.fromisoformat(stamp)
    latest = today.year - int(today.month < 7)
    if not date(latest, 7, 1) <= modified <= today:
        raise ValueError("Stale or future page date")
    # The 2018-22 accordion wraps its real table in a second table tag.
    page = re.sub(r'<table class="js-responsive-table"[^>]*>\s*(<table>.*?</table>)\s*</table>', r"\1", page, flags=re.S)
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", page, re.S))
    if len(tables) != len(SCHEDULES) or len(tables) != len(re.findall(r"<table\b", page)):
        raise ValueError("Missing or extra funding schedule")
    rows, skipped = [], []
    for group, (title, match) in enumerate(zip(SCHEDULES, tables)):
        before = page[tables[group-1].end() if group else 0:match.start()]
        if not clean(before).endswith(title) and group:
            raise ValueError("Changed historical schedule labels")
        body = match[1]
        trs = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        if not trs or len(trs) != body.count("</tr>"):
            raise ValueError("Incomplete schedule rows")
        header, *entries = trs
        headings = [clean(c) for c in re.findall(r"<th\b[^>]*>.*?</th>", header, re.S)]
        years = [fy(y) for y in (range(latest, 2024, -1), range(2025, 2021, -1), range(2021, 2017, -1))[group]]
        if headings != ["Financial year", *years] or ambiguous(header, "th", len(headings)):
            raise ValueError("Changed or missing financial years")
        rules = patterns(group)
        parsed = []
        for pos, entry in enumerate(entries, 1):
            cells = re.findall(r"<td\b[^>]*>.*?</td>", entry, re.S)
            label = clean(cells[0]).replace("' New entrant'", "'New entrant'") if cells else ""
            parsed.append((pos, label, cells, entry))
        counts = Counter(label for _, label, _, _ in parsed)
        for label in sorted(rules.keys() - counts.keys()):
            skipped.append(dict(schedule=title, missing=label))
        for pos, label, cells, entry in parsed:
            if (label not in rules or counts[label] != 1 or len(cells) != len(years) + 1
                    or ambiguous(entry, "td", len(cells))):
                skipped.append(dict(schedule=title, row=pos, item=label))
                continue
            for year, value in zip(years, cells[1:]):
                rate = clean(value)
                if not re.fullmatch(rules[label], rate):
                    skipped.append(dict(schedule=title, row=pos, item=label, year=year))
                else:
                    rows.append(dict(schedule=title, year=year, item=label, rate_aud=rate))
    return stamp, rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="Financial year such as 2026-27")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if today is None:
            try:
                today = datetime.now(ZoneInfo("Australia/Melbourne")).date()
            except ZoneInfoNotFoundError:
                # The July rollover is always AEST. Allow the latest possible
                # Victorian calendar date when zone data is unavailable.
                now = datetime.now(timezone(timedelta(hours=10)))
                today = (now + timedelta(hours=int(now.month not in range(5, 10)))).date()
        latest = today.year - int(today.month < 7)
        if args.year not in {fy(y) for y in range(2018, latest + 1)}:
            raise Invalid(f"Give a financial year from 2018-19 through {fy(latest)}")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.vec.vic.gov.au"}, timeout=16, max_bytes=500_000)
        stamp, rows, skipped = extract(page, today)
        selected = [r for r in rows if r["year"] == args.year]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        note = "Keep the printed date windows. This lookup cannot determine which rule applies."
        if args.year == "2025-26":
            note += (" Two schedules cover 2025-26. Some dated rows in the first table extend beyond"
                     " the financial year. Do not treat them as applicable throughout that year.")
        meta.update(currency="AUD", financial_year=args.year, note=note, total=len(rows), returned=len(selected),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not selected:
            return error_envelope(6, "No readable values for the year", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify indexation tables: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["financial_year"], "AUD", m["returned"], "of", m["total"], "readable values.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        last = None
        for row in data["results"]:
            if last != row["schedule"]:
                last = row["schedule"]
                print(last)
            print(row["item"], row["rate_aud"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
