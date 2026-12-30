#!/usr/bin/env python3
"""Check cell alignment with synthetic amounts and live base rates."""
from datetime import date
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text()


def fixture():
    rows, dates, updated, problems = cli.parse(PAGE, cli.heading("all-day", "base"), date(2026, 12, 23))
    assert not problems and len(rows) == 5 and dates == ["2026-07-01"] and updated == "2026-11-18"
    assert rows[0]["rates_nzd"]["Under 2 (including GST)"] == "$0.00"
    assert rows[1]["band"] == "80-99" and rows[1]["rates_nzd"]["2 and over (excluding GST)"] == "$9.00"
    assert rows[-1]["rates_nzd"]["20 Hours ECE (excluding GST)"] == "$29.00"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run(["all-day", "base"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] == m["total"] == len(data["results"]) > 0
    print("[PASS] live", m["total"], "band rows", m["effective_dates"], "partial", m["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
