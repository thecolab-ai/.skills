#!/usr/bin/env python3
"""ACT air monitoring fixture and live readings."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture hourly readings, missing values and station selection")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["hour_stations"] == 3
    assert any(r["pm2_5_1h_ug_m3"] is not None for r in rows)
    print(f"[PASS] live hourly air quality from {len(rows)} sites")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
