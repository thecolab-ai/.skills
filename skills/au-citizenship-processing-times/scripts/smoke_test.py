#!/usr/bin/env python3
"""Check all time periods offline and probe the national table once."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "times.html"


def check_fixture():
    rows, stamp = cli.parse_page(SAMPLE.read_text(encoding="utf-8"), date(2026, 12, 23))
    assert stamp == "2026-12-09T12:47"
    assert [row["p90"] for row in rows] == ["5 months", "5 months", "9 months", "4 months", "16 days"]
    assert rows[0]["p50"] == "35 days" and rows[1]["p25"] == "69 days"
    assert rows[2]["period"] == "From date of application to ceremony"
    assert rows[-1]["p25"] == "1 day"


def main():
    check_fixture()
    print("[PASS] fixture: all five periods and source units")
    data = cli.run(["times"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert len(data["results"]) == 5 and data["meta"]["latest_data"]
    assert {row["category"] for row in data["results"]} == {"conferral", "descent", "evidence"}
    print("[PASS] live: complete national table", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
