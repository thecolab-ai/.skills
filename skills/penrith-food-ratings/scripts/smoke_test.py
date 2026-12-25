#!/usr/bin/env python3
"""Check Scores on Doors search."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: Scores on Doors search")
    result = cli.query([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["returned"] == len(result["results"]) > 0
    assert all(r["inspection"] and r["name"] for r in result["results"])
    print("[PASS] live: Penrith ratings", result["meta"]["total"])
