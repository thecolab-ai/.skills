#!/usr/bin/env python3
"""Read Centrelink public holiday reporting and payment tables from Services Australia."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Services Australia"
URL = "https://www.servicesaustralia.gov.au/public-holiday-reporting-and-payment-dates"
LICENCE = "Services Australia © Commonwealth of Australia, CC BY 4.0. Dates reformatted."
NOTE = ("Published holiday schedule only. Dates may be historical. Applicability to an individual, "
        "actual reporting requirements and payment receipt are unknown.")
GROUPS = {"allowances": 6, "pension": 10}
COLUMNS = {
    "yes": ["normal_reporting_date", "new_reporting_date", "revised_payment_date", "next_payment_date"],
    "no": ["normal_payment_date", "revised_payment_date", "next_payment_date"],
}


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
        raise ValueError("Missing or repeated schedule element")
    return matches[0]


def calendar_day(cell):
    value = text(cell)
    day = datetime.strptime(value, "%A, %d %B %Y").date()
    if day.strftime("%A") != value.split(",")[0]:
        raise ValueError(f"Weekday does not match date {value}")
    return day.isoformat()


def table_rows(group, reporting, section):
    header = text(single(r'<span slot="header">(.*?)</span>', section)).replace("’", "'")
    expected = "If you have to report" if reporting == "yes" else "If you don't have to report"
    if header != expected:
        raise ValueError("Changed reporting condition")
    headings = [text(x).lower().replace(" ", "_") for x in re.findall(r"<th\b[^>]*>(.*?)</th>", section, re.S)]
    if headings and headings[-1] == "next_payment":
        headings[-1] += "_date"
    if headings != COLUMNS[reporting]:
        raise ValueError("Changed date columns")
    body = single(r"<tbody>(.*?)</tbody>", section)
    lines = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not lines or len(lines) != body.count("<tr") or text(body) != " ".join(map(text, lines)):
        raise ValueError("Empty or incomplete date table")
    rows = []
    previous = None
    for line in lines:
        cells = re.findall(r"<td>(.*?)</td>", line, re.S)
        if len(cells) != len(headings) or text(line) != " ".join(map(text, cells)):
            raise ValueError("Partial date row")
        days = list(map(calendar_day, cells))
        if (previous and days[0] <= previous) or days[-1] <= days[-2]:
            raise ValueError("Duplicate or unordered dates")
        previous = days[0]
        rows.append(dict(group=group, reporting=reporting, **dict(zip(headings, days))))
    return rows


def parse(page):
    if "</html>" not in page or 'rel="next"' in page or page.count("<table") != 4:
        raise ValueError("Expected four holiday tables on one page")
    updated = single(r'Page last updated:\s*(\d{1,2} \w+ \d{4})\.', page)
    stamp = datetime.strptime(updated, "%d %B %Y").date().isoformat()
    rows, payments, counts = [], {}, set()
    for group, count in GROUPS.items():
        section = single(rf'<h2\b[^>]*>Changes to {group} reporting and payment dates</h2>'
                         r'(.*?)</lit-accordion-group>', page)
        names = [text(x).rstrip(".") for x in re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)]
        if len(names) != count or len(set(names)) != count or not all(names):
            raise ValueError("Changed list of included payments")
        payments[group] = names
        tables = re.findall(r"<lit-accordion\s[^>]*>(.*?)</lit-accordion>", section, re.S)
        if len(tables) != 2:
            raise ValueError("Missing reporting or non-reporting table")
        for reporting, table in zip(COLUMNS, tables):
            records = table_rows(group, reporting, table)
            counts.add(len(records))
            rows.extend(records)
    if len(counts) != 1:
        raise ValueError("Unequal holiday table lengths, check source for missing dates")
    return stamp, payments, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", choices=GROUPS)
    parser.add_argument("--reporting", choices=COLUMNS, help="Does the published table require reporting?")
    parser.add_argument("--normal-date", help="YYYY-MM-DD, normal reporting date if yes, normal payment date if no")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.normal_date is not None:
            if not (args.group and args.reporting):
                raise InputError("--normal-date requires --group and --reporting")
            try:
                if date.fromisoformat(args.normal_date).isoformat() != args.normal_date:
                    raise ValueError()
            except ValueError:
                raise InputError("Use a valid YYYY-MM-DD normal date") from None
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.servicesaustralia.gov.au"}, timeout=15, max_bytes=700_000)
        stamp, payments, rows = parse(page)
        listed = len(rows)
        if args.group:
            rows = [r for r in rows if r["group"] == args.group]
            payments = {args.group: payments[args.group]}
        if args.reporting:
            rows = [r for r in rows if r["reporting"] == args.reporting]
        if args.normal_date:
            key = COLUMNS[args.reporting][0]
            rows = [r for r in rows if r[key] == args.normal_date]
            if not rows:
                raise InputError(f"No {key} {args.normal_date} in the published table. Changes unknown.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(payments=payments, listed=listed, returned=len(rows), paging_complete=True,
                    dates="Australian calendar dates as printed, no time of day", warning=NOTE)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified holiday schedule: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(LICENCE, "Updated", stamp, f"| {len(rows)} of {listed} rows")
            print(NOTE)
            for group, names in payments.items():
                print(group, ", ".join(names), sep=" | ")
            for row in rows:
                print(" | ".join(f"{key.replace('_', ' ')} {value}" for key, value in row.items()))
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
