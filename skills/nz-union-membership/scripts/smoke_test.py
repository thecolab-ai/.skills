#!/usr/bin/env python3
"""Check the saved reports, then the latest live one."""
from cli import main
from offline import live
from test_contract import check_fixture

if __name__ == "__main__":
    check_fixture()
    print("[PASS] saved reports")
    data = live(main, ["list", "--limit", "5"])
    if data:
        assert data["meta"]["unions_listed"] > 80 and data["results"][0]["members"] > 30000, data["meta"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["unions_listed"], "unions")
