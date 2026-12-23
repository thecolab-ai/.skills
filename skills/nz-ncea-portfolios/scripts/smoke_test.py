#!/usr/bin/env python3
"""Check school table and a live subject."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/table.html").read_text()


def fixture():
    rows = cli.parse(BODY)
    assert len(rows) == 6 and rows[0]["school_deadline"] == "2027-10-20"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--level", "2"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all(row["level"] == "Level 2" for row in result["results"])
    print("[PASS] Level 2 deadlines", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
