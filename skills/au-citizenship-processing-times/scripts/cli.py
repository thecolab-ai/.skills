#!/usr/bin/env python3
"""Read national Australian citizenship processing time percentiles."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://immi.homeaffairs.gov.au/citizenship/citizenship-processing-times/citizenship-processing-times"
OWNER = "Australian Government Department of Home Affairs"
TERMS = "CC BY 3.0 Australia with exceptions"
TYPES = {
    "conferral": "Australian citizenship by conferral (general eligibility and other situations)",
    "descent": "Australian citizenship by descent",
    "evidence": "Evidence of Australian citizenship",
}
DECISION = "From date of application to decision"
ROWS = (("conferral", DECISION), ("conferral", "From date of approval to ceremony"),
        ("conferral", "From date of application to ceremony"), ("descent", DECISION), ("evidence", DECISION))
PERCENTILES = (25, 50, 75, 90)
DURATION = r"[1-9]\d* (?:days?|months?)"
NOTE = ("National guide only. Individual times vary. Decisions include approvals, refusals, withdrawals "
        "and invalid applications. The timing table does not specify a reporting month.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_page(page, today):
    stamps = re.findall(r'<span id="pageModified"[^>]*>([^<]+)</span>', page)
    fields = re.findall(r'id="ctl00_PlaceHolderMain_PageSchemaHiddenField_Input" value="([^"]+)"', page)
    if len(stamps) != 1 or len(fields) != 1:
        raise ValueError("Missing or repeated Home Affairs update date or page content")
    updated = datetime.strptime(stamps[0].strip(), "%d/%m/%Y %I:%M %p")
    if not -1 <= (today - updated.date()).days <= 62:
        raise ValueError(f"Stale or future processing times page dated {updated.date()}")
    data = json.loads(html.unescape(fields[0]))
    if not isinstance(data, dict) or not isinstance(data.get("content"), list):
        raise ValueError("Home Affairs page format changed")
    blocks = [item.get("block") for item in data["content"]
              if isinstance(item, dict) and item.get("text") == "Processing times"]
    if len(blocks) != 1 or not isinstance(blocks[0], str) or blocks[0].count("<table") != 1:
        raise ValueError("Expected one citizenship processing table")
    block = blocks[0]
    table = re.search(r"<table\b.*?</table>", block, re.S)
    if not table:
        raise ValueError("Incomplete citizenship processing table")
    source = re.sub(r"<sup>\d+</sup>", "", table[0].replace("&nbsp;", " "))
    root = ET.fromstring(source)
    rows = root.findall("./tbody/tr")
    headers = ["Application type", "Period counted"] + [
        f"{p}% of applications are processed in:" for p in PERCENTILES]
    if (len(rows) != 6 or [c.text for c in rows[0]] != headers
            or not len(rows[1]) or rows[1][0].get("rowspan") != "3"):
        raise ValueError("Processing time columns or row span changed")
    results = []
    for index, (kind, period) in enumerate(ROWS):
        cells = [" ".join("".join(c.itertext()).split()) for c in rows[index + 1]]
        expected = [period] if index in (1, 2) else [TYPES[kind], period]
        if cells[:-4] != expected or not all(re.fullmatch(DURATION, v) for v in cells[-4:]):
            raise ValueError(f"Missing or changed {kind} figures for {period}")
        figures = {f"p{p}": v for p, v in zip(PERCENTILES, cells[-4:])}
        results.append({"category": kind, "application_type": TYPES[kind], "period": period, **figures})

    # The summary gives four of the five P90 values independently of the table.
    summary = " ".join(html.unescape(re.sub("<[^>]+>", " ", block[:table.start()])).split())
    values = re.findall(r"within (" + DURATION + r")\b", summary)
    if values != [results[i]["p90"] for i in (0, 1, 3, 4)]:
        raise ValueError("Summary missing or inconsistent with the 90th percentiles")
    return results, updated.isoformat(timespec="minutes")


def run(argv):
    parser = Parser(description=__doc__)
    periods = parser.add_subparsers(required=True).add_parser("times")
    periods.add_argument("--type", choices=TYPES)
    periods.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"immi.homeaffairs.gov.au"}, timeout=12, max_bytes=4_000_000)
        rows, updated = parse_page(page, datetime.now(timezone.utc).date())
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))
    results = [r for r in rows if not args.type or r["category"] == args.type]
    meta = provenance(URL, OWNER, licence=TERMS, latest_data=updated)
    meta.update(total=len(rows), returned=len(results), paging_complete=True,
                date_basis="Page last updated, time zone unspecified", note=NOTE)
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {TERMS} | {URL}")
        print(f"Page updated {meta['latest_data']} (zone unspecified), retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} periods in complete table. {NOTE}")
        for row in data["results"]:
            print(row["application_type"], row["period"], sep=" | ")
            print("  " + " | ".join(f"{p}%: {row[f'p{p}']}" for p in PERCENTILES))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
