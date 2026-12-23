#!/usr/bin/env python3
"""Check a trimmed XML export and a live public landmark lookup."""
from argparse import Namespace
from datetime import date
from pathlib import Path

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FILES / "catalogue.html").read_text()
XML = (FILES / "places.xml").read_bytes()
TODAY = date(2026, 12, 23)


def fixtures():
    _, period = cli.release(PAGE, TODAY)
    assert period == "2025-08"
    rows, count, newest = cli.parse(XML, period, Namespace(number=None, suburb=None, name="jubilee bridge"))
    assert count == 4 and newest == "2010-10-08"
    assert len(rows) == 1 and rows[0]["name"] == "Story Bridge"
    assert rows[0]["reference"] == "600240" and rows[0]["entry_date"] == "1992-10-21"


def main():
    fixtures()
    print("[PASS] fixture QHR reference, alternate names and dates")
    data = cli.lookup(["--number", "600065", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["name"] == "Brisbane City Hall" and row["reference"] == "600065"
    assert data["meta"]["source_count"] > 1000
    print("[PASS] live Brisbane City Hall", data["meta"]["latest_data"], row["entry_date"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
