#!/usr/bin/env python3
"""Read national monthly visa category medians from Australian Home Affairs."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-processing-times"
PUBLISHER = "Australian Government Department of Home Affairs"
LICENCE = "CC BY 3.0 Australia with exceptions"
PROGRAMS = {
    "Permanent Visa Program": {
        "Skilled (Permanent)": "skilled-permanent",
        "Partner (Provisional/Temporary)": "partner",
    },
    "Temporary Visa Program": {
        "Skilled (Temporary)": "skilled-temporary",
        "Student": "student",
        "Visitor": "visitor",
        "Working Holiday Maker": "working-holiday-maker",
    },
}
CATEGORIES = [slug for group in PROGRAMS.values() for slug in group.values()]
NOTE = ("Published category medians only. Subclasses can have different processing times. "
        "These figures cannot predict an individual decision.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(fragment):
    text = html.unescape(re.sub(r"<[^>]*>", " ", fragment)).replace("\u200b", "")
    return " ".join(text.split())


def parse(page, today):
    main = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if len(main) != 1 or main[0].count("Processing Times by visa category (median)") != 1:
        raise ValueError("Missing or repeated Home Affairs visa median section")
    section = main[0].split("Processing Times by visa category (median)")[1].split("<h2>")[0]
    groups = re.split(r"<h3>(.*?)</h3>", section, flags=re.S)
    if len(groups) != 5 or section.count("<table") != 2:
        raise ValueError("Expected permanent and temporary programme tables")
    results = []
    months = set()
    for i, (program, expected) in enumerate(PROGRAMS.items()):
        title, body = groups[1 + 2*i:3 + 2*i]
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
        if (plain(title) != program or len(rows) != len(expected) + 1 or body.count("<tr") != len(rows)
                or "</table>" not in body):
            raise ValueError(f"Incomplete or changed {program} table")
        header = [plain(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
        if len(header) != 3 or header[0] != "Visa Category" or header[2] != "Comments":
            raise ValueError(f"Unexpected {program} columns")
        month = datetime.strptime(header[1], "%B %Y")
        months.add(month.strftime("%Y-%m"))
        lag = (today.year - month.year) * 12 + today.month - month.month
        if not 0 <= lag <= 2:
            raise ValueError(f"Stale or future reporting period {header[1]}")
        for row in rows[1:]:
            cells = [plain(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) != 3 or not all(cells) or any("\ufffd" in c for c in cells):
                raise ValueError("Incomplete visa category, median or comments")
            category, duration, comments = cells
            if category not in expected:
                raise ValueError(f"Unexpected visa category in {program}")
            if not re.fullmatch(r"(?:Less than )?[1-9]\d* (?:days?|months?)", duration, re.I):
                raise ValueError(f"Unrecognised median or unit for {category}")
            results.append(dict(program=program, category=category, key=expected[category],
                                median=duration, department_comments=comments))
    if len(months) != 1 or {r["key"] for r in results} != set(CATEGORIES):
        raise ValueError("Inconsistent months or missing visa categories")
    return results, months.pop()


def run(argv):
    parser = Parser(description=__doc__)
    command = parser.add_subparsers(required=True).add_parser("medians", help="published visa categories")
    command.add_argument("--category", choices=CATEGORIES)
    command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"immi.homeaffairs.gov.au"}, timeout=12, max_bytes=4_000_000)
        rows, month = parse(page, datetime.now(timezone.utc).date())
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    results = [r for r in rows if not args.category or r["key"] == args.category]
    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=month)
    meta.update(total=len(rows), returned=len(results), paging_complete=True, note=NOTE)
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {LICENCE} | {URL}")
        print(f"Reporting month {meta['latest_data']}, retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} categories in complete tables. {NOTE}")
        for row in data["results"]:
            print(f"\n{row['program']} | {row['category']} | median {row['median']}")
            print("Department comments:", row["department_comments"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
