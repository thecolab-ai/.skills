#!/usr/bin/env python3
"""Exercise RBA loan grouping offline and the published table live."""
from datetime import date
from pathlib import Path

import cli


def check_fixture():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/lending.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, date(2026, 11, 24))
    assert meta["latest_data"] == "2026-10" and not meta["older_than_60_days"]
    assert rows[2] == dict(table="F6", purpose="Owner-occupier", repayment_type="Interest-only",
                           outstanding_percent_pa="1.05", new_percent_pa="1.06")
    assert rows[5]["purpose"] == "Investment" and rows[5]["new_percent_pa"] == "1.12"
    assert rows[8]["table"] == "F7" and rows[8]["new_percent_pa"] == "1.18"
    return page


def main():
    check_fixture()
    print("[PASS] fixture rate columns and purpose groups")
    result = cli.lookup(["all"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 9
    assert result["meta"]["unit"] == "percent per annum"
    print("[PASS] live RBA housing and business table", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
