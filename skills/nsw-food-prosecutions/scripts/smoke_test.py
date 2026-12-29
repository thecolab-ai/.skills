#!/usr/bin/env python3
"""Check NSW prosecution register."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: NSW prosecution register")
    result = cli.query([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["returned"] == len(result["results"])
    assert all(r["offence_dates"] and r["decision"] for r in result["results"])
    print("[PASS] live: NSW prosecutions", result["meta"]["total"])
