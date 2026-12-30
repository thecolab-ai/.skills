#!/usr/bin/env python3
"""Check a trimmed exhibition response and the live dates."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: periods, stale and expired entries")
    result = cli.query([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    assert all(r["start"] <= r["finish"] for r in result["results"])
    print("[PASS] live:", result["meta"]["total"], "records")
