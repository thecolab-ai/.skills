#!/usr/bin/env python3
"""Check salary table structure offline and read one live base scale."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/base.html").read_text()


def fixture():
    stamp, rows = cli.parse(BODY, "base")
    row, = rows
    assert stamp == "2024-09-23" and row["salary_from"] == "2023-12-01"
    assert row["annual_nzd"] == 60000 and row["indicative_hourly_nzd"] == "29.00"


def main():
    fixture()
    print("[PASS] final published column")
    result = cli.run(["base"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    row, = result["results"]
    assert row["step"] == "1" and row["annual_nzd"] > 0
    print("[PASS] live base scale", row["salary_from"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
