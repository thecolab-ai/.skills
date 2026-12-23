#!/usr/bin/env python3
"""Run the fixture first and then one live feed check."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture station readings, filters, stale data and failures")
    data = cli.lookup(["latest"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["feed_stations"] > 0
    assert any(r["observed_at"] and r["uv_index"] is not None for r in rows), "No fresh readings"
    print(f"[PASS] live ARPANSA feed, {len(rows)} stations, latest {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
