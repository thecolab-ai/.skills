#!/usr/bin/env python3
"""Daily station records and one live request."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture dates, quality flags, traces and missing days")
    data = cli.lookup(["--station", "009021", "--month", "2025-01"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    if not rows:
        assert data["meta"]["reporting_days"] == 0 and "No reports listed" in data["meta"]["notice"]
        print("[PASS] live series with no reports listed")
        return 0
    assert len(rows) == data["meta"]["days_in_month"] == 31
    assert any(r["maximum_c"]["value"] is not None for r in rows)
    print(f"[PASS] live Perth Airport series, first day {rows[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
