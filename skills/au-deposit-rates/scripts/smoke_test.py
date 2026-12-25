#!/usr/bin/env python3
"""Check deposit columns against the fixture and live F4.1."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/paid.csv"
    text = path.read_text(encoding="utf-8")
    rows, meta = cli.parse_table(text, "total", None, date(2026, 12, 23))
    assert meta["latest_data"] == "2026-10" and rows[0]["rate_percent_pa"] == "1.0"
    assert [row["series_id"] for row in rows] == ["PDROT", "PDROAT", "PDROTT", "PDRNTT"]
    return text


def main():
    check_fixtures()
    print("[PASS] fixture totals and deposit types")
    result = cli.lookup(["households"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == 4 and result["results"][-1]["series_id"] == "PDRNTH"
    print("[PASS] live RBA F4.1", result["meta"]["latest_data"], result["meta"]["months"], "months")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
