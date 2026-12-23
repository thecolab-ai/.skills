#!/usr/bin/env python3
"""Gold Coast water quality report and one live request."""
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
    assert len(rows) == data["meta"]["reporting_sites"] > 0
    assert any(r["sampled_at"] is not None for r in rows)
    print(f"[PASS] live council reports from {len(rows)} sites")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
