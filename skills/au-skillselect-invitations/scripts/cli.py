#!/usr/bin/env python3
"""Read the current published SkillSelect subclass 189 invitation round."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://immi.homeaffairs.gov.au/visas/working-in-australia/skillselect/rounds/invitation-rounds"
OWNER = "Australian Government Department of Home Affairs"
LICENCE = "CC BY 3.0 Australia for covered material"
VISA = "Skilled Independent visa (subclass 189)"
NOTE = ("Historical round only. A newer round may be unpublished. Scores describe invitations only. "
        "No state or territory nominations. Missing occupations and eligibility remain unknown.")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def current_block(page):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete invitation page")
    # The public page renders its tabs from an HTML-encoded JSON value.
    raw, = re.findall(r'PageSchemaHiddenField_Input" value="([^"]+)"', page)
    content = json.loads(html.unescape(raw))["content"]
    block, = [item["block"] for item in content if item["text"] == "Current round"]
    return block


def records(table, headings):
    root = ET.fromstring(table.replace("&nbsp;", " "))
    if [node.tag for node in root] != ["thead", "tbody"] or len(root[0]) != 1 or not len(root[1]):
        raise ValueError("Missing or repeated table section")
    rows = []
    for row in [root[0][0], *root[1]]:
        if (row.tag != "tr" or len(row) != len(headings)
                or any(c.tag not in ("th", "td") or "rowspan" in c.attrib or "colspan" in c.attrib for c in row)):
            raise ValueError("Unexpected invitation table row")
        rows.append([" ".join("".join(c.itertext()).split()) for c in row])
    if rows[0] != headings:
        raise ValueError("Changed invitation columns")
    return rows[1:]


def parse(block, today):
    label, = re.findall(r'Invitations issued on (\d{1,2} [A-Za-z]+ \d{4})</h3>', block)
    day = datetime.strptime(label, "%d %B %Y").date()
    if (day > today or f"SkillSelect invitation round on {label}." not in block
            or re.search(r"""rel=['"]next""", block) or "\ufffd" in block):
        raise ValueError("Future, inconsistent or paged invitation round")
    # Exclude the separate cumulative program-year table.
    round_part, _, _ = block.partition("Total invitations issued during ")
    if round_part.count("<table") != 2 or "Invitations issued by occupation and minimum score invited" not in round_part:
        raise ValueError("Changed current round layout")
    summary, occupations = re.findall(r"<table\b.*?</table>", round_part, re.S)
    (visa, count), = records(summary, ["Visa subclass", "Total EOIs Invited"])
    if visa != VISA or not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*", count):
        raise ValueError("Expected one subclass 189 invitation total")
    values = records(occupations, ["Occupation*", "Minimum points score", "Tie break date"])
    counts = Counter(name.casefold() for name, _, _ in values)
    rows = []
    for name, points, printed in values:
        if not name or not re.fullmatch(r"[1-9]\d*", points):
            raise ValueError("Missing occupation or invalid minimum points")
        warnings = []
        if counts[name.casefold()] > 1:
            warnings.append("Occupation repeated by source. All occurrences retained.")
        try:
            tie = datetime.strptime(printed, "%d/%m/%Y").date()
            if tie > day:
                raise ValueError
        except ValueError:
            tie = None
            warnings.append("Tie break missing, invalid or after round. Actual date unknown.")
        rows.append(dict(occupation=name, minimum_points=int(points), tie_break_printed=printed or None,
                         tie_break_date=tie.isoformat() if tie else None, warnings=warnings))
    return day, int(count.replace(",", "")), rows


def lookup(args):
    term = " ".join((args.occupation or "").split()).casefold()
    if args.occupation is not None and not term:
        raise InvalidInput("Enter a non-blank occupation")
    page = nzfetch.fetch_text(URL, allowed_hosts={"immi.homeaffairs.gov.au"}, timeout=15, max_bytes=4_000_000)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    day, count, rows = parse(current_block(page), today)
    selected = [r for r in rows if term in r["occupation"].casefold()]
    if not selected:
        raise InvalidInput(f"No matching occupation in the {day} table. Invitation status unknown.")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=day.isoformat())
    meta.update(visa=VISA, total_eois_invited=count, table_rows=len(rows), returned=len(selected),
                distinct_occupations=len({r["occupation"].casefold() for r in rows}),
                paging_complete=True, warning=NOTE)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--occupation", help="substring of the published occupation label")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, ET.ParseError, nzfetch.FetchError, RecursionError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify SkillSelect round: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{VISA} | {meta['latest_data']} | {meta['total_eois_invited']:,} EOIs invited across the round")
        print(f"{meta['returned']} of {meta['table_rows']} rows | {meta['distinct_occupations']} distinct occupations "
              f"on one page\n{NOTE}")
        for row in data["results"]:
            print(f"{row['occupation']} | minimum {row['minimum_points']} points | "
                  f"tie break {row['tie_break_date'] or 'unknown'} (printed {row['tie_break_printed'] or 'blank'})")
            for warning in row["warnings"]:
                print("  " + warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
