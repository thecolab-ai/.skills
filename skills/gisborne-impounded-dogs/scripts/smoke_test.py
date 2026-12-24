#!/usr/bin/env python3
"""Check a Gisborne public register live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture intake times, privacy and failures")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row = data["results"][0]
    assert row["impound_id"] and row["impounded_local"]
    print("[PASS] live Gisborne", data["meta"]["latest_data"], data["meta"]["total"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
