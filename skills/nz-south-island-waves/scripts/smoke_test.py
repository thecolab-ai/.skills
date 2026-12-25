#!/usr/bin/env python3
"""Read one six-hour window from a South Island buoy."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture UTC, flags, variable columns and stale values")
    data = cli.run(["Tasman Bay", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] source unreachable or no data:", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    assert data["meta"]["station_id"] and data["results"][0]["time_utc"] == data["meta"]["latest_data"]
    if data["meta"]["stale"]:
        print("[FAIL] live measurements stale")
        return 1
    print("[PASS] live Tasman Bay", len(data["results"]), "observations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
