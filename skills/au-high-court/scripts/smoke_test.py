#!/usr/bin/env python3
"""Check judgment fields in the register."""
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "judgments.html"


def check_fixture():
    rows, start, end, total = cli.parse(SAMPLE.read_text(), 1, {"case_number": "M105/2025"})
    assert start == end == total == 1
    assert rows[0]["citation"] == "[2026] HCA 42" and rows[0]["date"] == "2026-11-11"


def main():
    check_fixture()
    print("[PASS] fixture: dated citation")
    data = cli.run(["--case-number", "S170/2025"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert any(r["citation"] == "[2026] HCA 40" and r["case_numbers"] == "S170/2025"
               for r in data["results"])
    print("[PASS] live: S170/2025 includes [2026] HCA 40")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
