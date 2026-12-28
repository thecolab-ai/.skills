#!/usr/bin/env python3
"""Check historical fireball reports."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: Fireball fields and date line")
    result = cli.query([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    assert all(-57 <= r["latitude"] <= -10 for r in result["results"])
    print("[PASS] live: located regional reports", len(result["results"]))
