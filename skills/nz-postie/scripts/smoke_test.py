#!/usr/bin/env python3
"""Check weekly hours, holiday notices and closures."""
from pathlib import Path

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/stores.html").read_text(encoding="utf-8")


def check_fixture():
    first, second = cli.parse(PAGE)
    assert first["holiday_hours"] == ["Old special hours", "Saturday & Sunday closed"]
    assert first["weekly_hours"]["sunday"] == "Closed"
    assert second["holiday_hours"] is None and second["weekly_hours"]["monday"] is None


def main():
    check_fixture()
    print("[PASS] fixture holiday hours and closure")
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
