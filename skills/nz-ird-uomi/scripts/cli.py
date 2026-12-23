#!/usr/bin/env python3
"""Canonical Python CLI for nz-ird-uomi."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/managing-my-tax/penalties-and-interest/interest-on-overpayments-and-underpayments"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def parse_rates(page, today):
    tables = re.findall(r'<table class="table-ird">.*?</table>', page, re.S)
    updates = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    if (len(tables) != 1 or len(updates) != 1 or
            "<h2>Interest rates on overpayments or underpayments</h2>" not in page):
        raise ValueError("Missing or ambiguous IRD rates table or page date")
    updated = datetime.strptime(updates[0].strip(), "%d %b %Y").date()
    if updated > today or updated < date(2026, 7, 8):
        raise ValueError(f"Unexpected IRD update date {updated}, check for stale data")

    table = ET.fromstring(tables[0].replace("&nbsp;", " "))
    expected = ["When interest rate started", "Interest rate we charge", "Interest rate we pay"]
    if ([node.tag for node in table] != ["thead", "tbody"] or len(table[0]) != 1 or
            [node.text for node in table.findall("./thead/tr/th")] != expected):
        raise ValueError("Unexpected IRD charge/pay column headings")
    rows = []
    for tr in table[1]:
        if tr.tag != "tr" or len(tr) != 3 or any(c.tag != "td" or len(c) for c in tr):
            raise ValueError("Incomplete or unexpected IRD row")
        start, charged, paid = [(cell.text or "").strip() for cell in tr]
        effective = datetime.strptime(start, "%d %B %Y").date().isoformat()
        if rows and effective >= rows[-1]["effective_from"]:
            raise ValueError("Expected distinct rate changes newest first")
        if not all(re.fullmatch(r"[0-9]{1,2}\.[0-9]{2}%", x) for x in (charged, paid)):
            raise ValueError(f"Missing or invalid percentage for {effective}")
        rows.append(dict(effective_from=effective, underpayment_charged=charged,
                         overpayment_paid=paid))
    # Detect loss of any previously published change, including an interior row.
    known = {"2019-08-29", "2020-05-08", "2022-05-10", "2022-08-30", "2023-01-17",
             "2023-05-09", "2023-08-29", "2025-01-16", "2025-05-08", "2026-01-16"}
    if not known.issubset({r["effective_from"] for r in rows}):
        raise ValueError("IRD rate history is incomplete or has changed")
    return updated, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="IRD use of money interest rate history", allow_abbrev=False)
    parser.add_argument("--on", metavar="YYYY-MM-DD", help="select the last start on or before an NZ date")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        day = None
        if args.on is not None:
            try:
                day = date.fromisoformat(args.on)
                if day.isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --on YYYY-MM-DD") from None
        today = datetime.now(NZ).date()
        if day and day > today:
            raise InputError("Future dates are outside this historical lookup")
        page = nzfetch.fetch_text(SOURCE_URL, timeout=10, max_bytes=1_000_000,
                                  allowed_hosts={"www.ird.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, rows = parse_rates(page, today)
        meta.update(latest_data=updated.isoformat(), timezone="Pacific/Auckland",
                    unit="percent per annum", published=len(rows), complete=True)
        if day:
            meta["on"] = day.isoformat()
            rows = [r for r in rows if r["effective_from"] <= day.isoformat()][:1]
            if not rows:
                raise InputError("Date precedes the published IRD rate history")
        if (day or today) > updated:
            meta["warning"] = f"IRD page last updated {updated}. Any later changes are unverified."
        meta["returned"] = len(rows)
        payload = result_envelope(rows, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        payload = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                 f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        payload = error_envelope(6, str(exc), meta)

    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"IRD UOMI, annual rates | {len(rows)} of {meta['published']} published changes (NZ dates)")
        for row in rows:
            print(f"From {row['effective_from']}  charged on underpayments {row['underpayment_charged']}"
                  f"  paid on overpayments {row['overpayment_paid']}")
        print(f"{PUBLISHER} ({LICENCE}) {SOURCE_URL}")
        print(f"Updated {updated} | retrieved {meta['retrieved_at']}")
        if "warning" in meta:
            print(meta["warning"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
