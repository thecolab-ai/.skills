#!/usr/bin/env python3
"""Check the current weekly summary."""
from test_contract import cli, fixtures, partial_rows


if __name__ == "__main__":
    fixtures()
    partial_rows()
    print("[PASS] fixture: counts, missing medians and inconsistent regional totals")
    data = cli.query(["cities"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert {r["city"] for r in data["results"]} | set(data["meta"]["skipped"]) == cli.CITIES
    print("[PASS] live: cities", data["meta"]["latest_data"])
