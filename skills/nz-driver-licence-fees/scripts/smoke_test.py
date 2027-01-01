#!/usr/bin/env python3
"""Check both MAP pages and merged table cells."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
FEES = (ROOT / "fees.html").read_text()
TESTS = (ROOT / "tests.html").read_text()


def fixtures():
    assert cli.modified(FEES, date(2026, 12, 23)) == "2026-10-19"
    rows, skipped = cli.parse_fees(FEES)
    assert not skipped
    assert rows[1]["classes"] == [2, 3, 5] and rows[1]["cost_nzd"] == "77.50"
    assert rows[2]["stage"] == "Learner licence costs" and rows[2]["cost_nzd"] == "27.10"
    assert rows[-2]["classes"] == [1] and rows[-2]["cost_nzd"] == "71.90"
    assert rows[-1]["classes"] == list(range(1, 7))
    assert "twice" in cli.parse_conditions(TESTS)[1]


def main():
    fixtures()
    print("[PASS] fixture MAP class and stage row spans")
    data = cli.read(["--class", "1"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert {r["fee"] for r in data["results"]} == set(cli.HEADINGS)
    assert data["meta"]["test_conditions"]["latest_data"] and data["meta"]["latest_data"]
    print("[PASS] live Work and Income fee and test pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
