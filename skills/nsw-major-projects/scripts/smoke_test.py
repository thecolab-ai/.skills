#!/usr/bin/env python3
"""Check an exhibition listing against the project page."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: project identity, Sydney dates and page transition")
    result = cli.query(["--limit", "1"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    if result["meta"]["total"] == 0:
        assert not result["results"] and "No projects listed" in result["meta"]["warning"]
        raise SystemExit(0)
    row, = result["results"]
    assert row["stage"] == "Exhibition" and row["start_date"] <= row["end_date"]
    print("[PASS] live:", row["number"], row["end_date"])
