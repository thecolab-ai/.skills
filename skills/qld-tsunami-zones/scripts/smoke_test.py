#!/usr/bin/env python3
"""Check Townsville planning map attributes."""
from test_contract import BOX, cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: QFD map attributes and intersections")
    result = cli.query(list(BOX))
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert any("TOWNSVILLE" in row["LGA_Name"] for row in result["results"])
    print("[PASS] live: Townsville", result["meta"]["latest_data"])
