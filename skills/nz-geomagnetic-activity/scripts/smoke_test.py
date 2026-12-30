#!/usr/bin/env python3
"""One small MANA download, without printing the derived product."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture UTC and NZ times, gaps and stale data")
    data = cli.run(["eyr", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network:", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    assert data["meta"]["station"] == "Eyrewell"
    assert data["results"][0]["time_utc"] == data["meta"]["latest_data"]
    if data["meta"]["stale"]:
        print("[FAIL] live Eyrewell data stale")
        return 1
    print("[PASS] live Eyrewell half-hour feed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
