#!/usr/bin/env python3
"""NCA report and one live request."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture timestamps, latest values, missing data and site selection")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) + data["meta"]["skipped_count"] == data["meta"]["total"]
    assert any(r["beach_status"] is not None for r in rows)
    print(f"[PASS] live NCA notices from {len(rows)} sites")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
