#!/usr/bin/env python3
"""Check signed cents and live IPEA office data."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/expenses.csv").read_bytes()


def check_fixture():
    counts, results = cli.aggregate(SAMPLE, *cli.period("2026Q3")[:3], "Electorate", "sample")
    assert counts["source_records"] == 5 and not counts["partial"] and len(results) == 2
    assert results[0]["total_aud"] == "118.29" and len(results[0]["names"]) == 2
    assert results[0]["by_category_aud"]["Office Administration"] == "12.99"


def main():
    check_fixture()
    print("[PASS] fixture: signed amounts, title changes and multiple offices")
    data = cli.run(["2026Q3", "--electorate", "Calwell"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["meta"]["latest_data"] == "2026-09-30"
    assert all(r["electorates"] == ["CALWELL"] for r in data["results"])
    print("[PASS] live Calwell", data["meta"]["matched_records"], "rows",
          [r["total_aud"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
