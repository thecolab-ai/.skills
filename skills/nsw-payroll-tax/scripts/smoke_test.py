#!/usr/bin/env python3
"""Check NSW payroll tax fixtures and one live threshold page."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/thresholds.html"
    page = path.read_text(encoding="utf-8")
    rows, monthly, _ = cli.parse(page, date(2026, 12, 23))
    assert len(rows) == 2 and rows[0]["tax_free_threshold_aud"] == 1456000
    assert monthly[-1]["registration_threshold_aud"] == 151918
    return page


def main():
    check_fixtures()
    print("[PASS] fixture annual and monthly thresholds")
    result = cli.lookup(["monthly"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 3
    print("[PASS] live Revenue NSW", result["meta"]["latest_data"], "monthly thresholds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
