#!/usr/bin/env python3
"""Check Guitar Factory listings."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: Guitar Factory listings")
    result = cli.query(["yamaha"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["returned"] == len(result["results"]) > 0
    assert all(r["price_aud"] and r["title"] for r in result["results"])
    print("[PASS] live: Guitar Factory", result["meta"]["total"])
