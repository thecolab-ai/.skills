#!/usr/bin/env python3
"""Check the saved fee pages, then one live page on each host."""
from cli import main
from offline import live
from test_contract import check_fixture

if __name__ == "__main__":
    check_fixture()
    print("[PASS] saved fee pages")
    for register, size in (("incorporated-societies", 2), ("limited-partnerships", 5), ("retirement-villages", 8)):
        data = live(main, ["fees", register])
        if data:
            assert len(data["results"]) >= size and not data["meta"]["partial"], data
            print("[PASS] live", register, len(data["results"]), "rows, page updated", data["meta"].get("latest_data"))
