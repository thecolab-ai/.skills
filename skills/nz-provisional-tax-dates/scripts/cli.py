#!/usr/bin/env python3
"""Canonical Python CLI for nz-provisional-tax-dates."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from html import unescape
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/income-tax/provisional-tax/paying-your-provisional-tax/payment-dates-for-provisional-tax"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


# Keep the filing condition next to the table it identifies, especially for AIM.
SCHEDULES = {
    "ratio": ("Ratio option", "ratio option", 6),
    "standard-estimation": ("Standard or estimation option", "generally pay 3 instalments", 3),
    "aim-monthly": ("Accounting income method (AIM)", "file monthly GST returns", 12),
    "aim-two-monthly": ("Accounting income method (AIM)", "2 or 6-monthly GST returns", 6),
}


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def instalments(markup, expected):
    table = ET.fromstring(markup.replace("&nbsp;", " "))
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 1
            or [e.text for e in table.findall("./thead/tr/th")] != ["Instalment", "Due date"]
            or len(table[1]) != expected):
        raise ValueError("Unexpected IRD schedule headings or instalment count")
    rows = []
    for n, row in enumerate(table[1], 1):
        if row.tag != "tr" or len(row) != 2 or any(c.tag != "td" or len(c) for c in row):
            raise ValueError("Unexpected instalment row")
        label, due = [(c.text or "").strip() for c in row]
        if label != str(n) or not re.fullmatch(r"[0-9]{1,2} [A-Za-z]+", due):
            raise ValueError("Missing or unexpected instalment number or date")
        datetime.strptime(due + " 2000", "%d %B %Y")
        rows.append(dict(instalment=n, due_date=due))
    if len({r["due_date"] for r in rows}) != expected:
        raise ValueError("Duplicate due date in schedule")
    return rows


def parse(page, today):
    stamps = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    if len(stamps) != 1 or "standard balance date of 31 March" not in text(page):
        raise ValueError("Missing update or standard balance date")
    updated = datetime.strptime(stamps[0], "%d %b %Y").date()
    if not 0 <= (today - updated).days <= 365:
        raise ValueError(f"Stale or future IRD schedule update {updated}")
    parts = re.split(r'(<table class="table-ird">.*?</table>)', page, flags=re.S)
    if len(parts) != 9 or page.count('<table') != 4:
        raise ValueError("Expected four complete IRD schedules")
    result = []
    heading = None
    for i, (key, (title, phrase, count)) in enumerate(SCHEDULES.items()):
        before, table = parts[2*i:2*i+2]
        headings = re.findall(r"<h2>(.*?)</h2>", before, re.S)
        if headings:
            heading = text(headings[-1])
        notes = re.findall(r"<p>(.*?)</p>", before, re.S)
        if heading != title or not notes or phrase not in text(notes[-1]):
            raise ValueError(f"Changed heading or filing condition for {key}")
        result.append(dict(schedule=key, option=heading, conditions=text(notes[-1]),
                           instalments=instalments(table, count)))
    return updated.isoformat(), result


def lookup(argv):
    parser = ArgumentParser(description="IRD provisional tax payment dates for 31 March balance dates",
                            allow_abbrev=False)
    parser.add_argument("--schedule", choices=SCHEDULES, help="one schedule, default all")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=10, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, rows = parse(page, datetime.now(NZ).date())
        meta.update(latest_data=updated, timezone="Pacific/Auckland", balance_date="31 March",
                    total=len(rows), paging_complete=True,
                    scope="Published day and month only. No year, holiday adjustments or personal deadlines.")
        if args.schedule:
            rows = [r for r in rows if r["schedule"] == args.schedule]
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"NZ provisional tax | 31 March balance date | {meta['returned']} of {meta['total']} schedules")
        print(meta["scope"])
        for row in data["results"]:
            print(row["option"], row["conditions"])
            for item in row["instalments"]:
                print(f"  {item['instalment']:2}  {item['due_date']}")
        print(f"{PUBLISHER} ({LICENCE}) updated {meta['latest_data']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
