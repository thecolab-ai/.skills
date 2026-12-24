#!/usr/bin/env python3
"""Check Selwyn course details and pagination."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/courses.html").read_text()


def fixture():
    rows, last, skipped = cli.parse(BODY, 1, None)
    assert last == 1 and not skipped and rows[0]["advertised_fee"] == "$45.00 incl. GST"
    assert rows[0]["end"].endswith("+12:00") and rows[0]["start"].endswith("+13:00")


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and result["meta"]["page"] == 1
    print("[PASS] first page", result["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
