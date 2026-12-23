#!/usr/bin/env python3
"""Offline fixture checks and one live WA SharkSmart map read."""
import cli
from test_contract import check_feed


def main():
    check_feed()
    print("[PASS] fixture grouped reports, time window, filters, schema and network errors")
    result = cli.run(["activity", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] " + error["message"])
            return 0
        print("[FAIL] " + error["message"])
        return error["code"]
    meta = result["meta"]
    rows = result["results"]
    assert meta["returned"] == len(rows) == meta["in_window"] > 0
    assert rows[0]["feed_time"] == meta["latest_data"]
    assert rows[-1]["feed_time"] >= meta["window_start"]
    print(f"[PASS] live SharkSmart returned {len(rows)} reports in seven days")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
