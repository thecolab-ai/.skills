#!/usr/bin/env python3
"""Check hours and address conflicts."""
from pathlib import Path

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/locations.html").read_text(encoding="utf-8")


def check_fixture():
    first, second = cli.parse(PAGE)
    assert first["hours_text"][-1] == "Closed Public Holidays"
    assert first["also_listed_for"] == ["Other"] and second["warning"]


def main():
    check_fixture()
    print("[PASS] fixture duplicate addresses and closure")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["total"] == len(rows)
    print(f"[PASS] live directory returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
