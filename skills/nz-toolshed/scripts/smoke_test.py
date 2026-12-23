#!/usr/bin/env python3
"""Check holiday rows and run a single live request."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/schedule.html").read_text(encoding="utf-8")


def check_fixture():
    national, regional, empty = cli.parse(SAMPLE, "2099-01-01")
    assert national["date"] is None and national["warning"] and "Branch A OPEN" in national["label"]
    assert regional["date"] == "2099-01-01" and regional["closed_in_red"] == ["Branch B"]
    assert regional["hours"] == "10.00am - 4.00pm" and empty["hours"] is None


def main():
    check_fixture()
    print("[PASS] fixture store exceptions, no stores and date conflict")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and len(rows) == result["meta"]["total"]
    assert all(r["notice"] and (r["date"] or r["warning"]) for r in rows)
    print(f"[PASS] live schedule with {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
