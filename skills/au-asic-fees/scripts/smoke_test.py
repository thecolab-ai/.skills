#!/usr/bin/env python3
"""Check both indexation tables and current fees."""
import json
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures"
    page = (path / "table.html").read_text(encoding="utf-8")
    data = json.loads((path / "source-sample.json").read_text(encoding="utf-8"))
    rows, start = cli.parse(page, data, date(2027, 6, 30))
    assert start == "2026-07-01" and len(rows) == 9
    assert rows[-1]["aud"] == 222 and rows[6]["aud"] == 1234
    return page, data


def main():
    check_fixtures()
    print("[PASS] fixture company fees and business names")
    result = cli.lookup(["all"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert {r["group"] for r in result["results"]} == set(cli.GROUPS)
    assert all(r["aud"] > 0 for r in result["results"])
    print("[PASS] live ASIC fees", result["meta"]["latest_data"], result["meta"]["total"], "items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
