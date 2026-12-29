#!/usr/bin/env python3
"""Check simultaneous classes and one live schedule."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
BODY = (ROOT / "tests/fixtures/source-sample.html").read_text(encoding="utf-8")


def fixtures():
    rows, skipped, missing, empty = cli.parse(BODY)
    assert not empty and not skipped and not missing
    assert [r["day"] for r in rows] == ["Monday", "Saturday", "Tuesday", "Tuesday"]
    assert rows[0]["class_name"] == "Test & Move" and rows[1]["start"] == "1:45pm"
    assert [r["pool"] for r in rows] == [None, None, "Pool A", "Pool B"]
    assert [r["duration_minutes"] for r in rows] == [25, 25, 35, 55]


def main():
    fixtures()
    print("[PASS] fixture weekdays, pool labels and durations")
    result = cli.lookup(["--json"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert not result["meta"]["partial"] or result["meta"]["total"] == 0, result["meta"]
    print("[PASS] live weekly classes", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
