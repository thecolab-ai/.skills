#!/usr/bin/env python3
"""Check DAFF monthly test rows."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: DAFF merged test rows")
    result = cli.query([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["returned"] == len(result["results"]) > 0
    assert all(r["date_of_fail"].startswith(result["meta"]["latest_data"]) for r in result["results"])
    print("[PASS] live: DAFF", result["meta"]["latest_data"], len(result["results"]))
