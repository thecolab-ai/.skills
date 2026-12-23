#!/usr/bin/env python3
"""Check offline and live council map records."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture amenity flags, hours, bounds, counts and failures")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["meta"]["layer_total"] == len(data["results"]) > 0
    assert any(r["hours"] for r in data["results"])
    print("[PASS] live points with matching layer count", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
