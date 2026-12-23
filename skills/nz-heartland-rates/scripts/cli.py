#!/usr/bin/env python3
"""Canonical Python CLI for nz-heartland-rates."""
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

SOURCE_URL = "https://www.heartland.co.nz/savings-and-deposits/interest-rates"
PUBLISHER = "Heartland Bank"
LICENCE = "Heartland Bank copyright. Non-commercial use only. No redistribution without written permission."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


TERMS = ("1 month", "2 months", "3 months", "4 months", "5 months", "6 months",
         "9 months", "12 months", "15 months", "18 months", "2 years", "3 years", "4 years", "5 years")
ACCOUNTS = {
    "Call accounts": {"Digital Saver", "Cash PIE", "Direct Call", "Business Call"},
    "Savings accounts": {"32 day Notice Saver", "90 day Notice Saver"},
}


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def table_rows(markup):
    table = ET.fromstring(markup)
    rows = []
    for row in table:
        if row.tag == "thead":
            continue
        if row.tag != "tr" or any(c.tag != "td" for c in row):
            raise ValueError("Unexpected deposit row")
        cells = [" ".join("".join(c.itertext()).split()) for c in row]
        if len(cells) < 2 or not re.fullmatch(r"\d{1,2}\.\d{2}% p\.a\.", cells[1]):
            raise ValueError("Missing or unexpected annual interest rate")
        rows.append(cells)
    return rows


def savings(page):
    tables = re.findall(r'<h2 class="mb-2">\s*([^<]+)</h2>\s*<p [^>]+>([^<]+)</p>\s*'
                        r'(<table class="white-background account-rates">.*?</table>)', page, re.S)
    if len(tables) != 2 or {title.strip() for title, _, _ in tables} != set(ACCOUNTS):
        raise ValueError("Expected both call and savings tables")
    result = []
    for title, note, table in tables:
        rows = table_rows(table)
        expected = ACCOUNTS[title.strip()]
        if (len(rows) != len(expected) or {r[0] for r in rows} != expected or
                "calculated daily and paid monthly" not in note or "variable" not in note):
            raise ValueError("Savings coverage or interest conditions changed")
        for cells in rows:
            if len(cells) != 3 or cells[2] != "Learn More":
                raise ValueError("Unexpected savings columns")
            result.append(dict(group=title.strip(), account=cells[0], rate=cells[1],
                               interest_terms=clean(note)))
    return result, {}


def deposits(page):
    tables = re.findall(r'(<table class="white-background td-rates">.*?</table>)\s*'
                        r'<p[^>]*>(.*?)</p>', page, re.S)
    limits = re.findall(r'<p[^>]*>([^<]*Minimum term deposit investment.*?)</p>', page, re.S)
    if len(tables) != 1 or len(limits) != 1:
        raise ValueError("Missing or ambiguous term rates or deposit limits")
    table, note = tables[0]
    note, limits = clean(note), clean(limits[0])
    if not (note.startswith("*Term PIE") and "standard Term Deposits" in note and
            note.endswith(".") and re.search(r"Minimum term deposit investment \$[\d,]+\. Maximum \$[\d,]+\.", limits)):
        raise ValueError("Term deposit conditions changed or incomplete")
    headers = [x.text for x in ET.fromstring(table).findall("./thead/tr/th")]
    if headers != ["Term", "Interest rate", "Interest frequency*", "Term PIE available?"]:
        raise ValueError("Unexpected term rate columns")
    rows = table_rows(table)
    if tuple(r[0] for r in rows) != TERMS:
        raise ValueError("Term deposit maturities changed or incomplete")
    result = []
    for row in rows:
        if len(row) != 4 or not row[2] or row[3] not in ("Yes", "No"):
            raise ValueError("Missing frequency or Term PIE availability")
        result.append(dict(term=row[0], rate=row[1], interest_frequency=row[2], term_pie_available=row[3]))
    return result, dict(frequency_note=note, deposit_limits_nzd=limits)


def lookup(argv):
    parser = ArgumentParser(description="Heartland Bank NZ savings and term deposit rates")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("savings", "call and notice accounts"), ("terms", "term deposits and Term PIE")):
        commands.add_parser(name, help=help_text).add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=10, allowed_hosts={"www.heartland.co.nz"},
                                  max_bytes=1_000_000)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        dates = re.findall(r"Rates are current as at ([A-Za-z]+, \d{1,2} [A-Za-z]+ \d{4})\.", page)
        if len(dates) != 1 or "</html>" not in page:
            raise ValueError("Incomplete Heartland page or missing as-at date")
        as_at = datetime.strptime(dates[0], "%A, %d %B %Y").date()
        if not 0 <= (datetime.now(NZ).date() - as_at).days <= 1:
            raise ValueError(f"Stale or future Heartland rates dated {as_at}")
        rows, notes = deposits(page) if args.command == "terms" else savings(page)
        meta.update(latest_data=as_at.isoformat(), timezone="Pacific/Auckland",
                    total=len(rows), paging_complete=True, **notes)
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
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | all {meta['total']} listed rates in selection as at {meta['latest_data']} NZ")
        for row in data["results"]:
            if "account" in row:
                print(f"{row['account']} | {row['rate']} | {row['interest_terms']}")
            else:
                print(f"{row['term']} | {row['rate']} | {row['interest_frequency']} | "
                      f"Term PIE available? {row['term_pie_available']}")
        if "frequency_note" in meta:
            print(meta["frequency_note"])
            print("NZD", meta["deposit_limits_nzd"])
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
