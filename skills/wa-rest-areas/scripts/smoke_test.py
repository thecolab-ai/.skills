#!/usr/bin/env python3
"""Check stopping place fixtures and a live first page."""
import cli
from test_contract import check_places


def main():
    check_places()
    print("[PASS] fixture null counts, facilities, paging, source changes and network errors")
    data = cli.run(["find", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] " + error["message"])
            return 0
        print("[FAIL] " + error["message"])
        return error["code"]
    meta = data["meta"]
    assert meta["directory_total"] == meta["matches"] >= len(data["results"]) > 0
    assert meta["latest_data"] and meta["next_page"] == 2 and len(data["results"]) == 25
    print(f'[PASS] live {meta["directory_total"]} places in the WA directory dated {meta["latest_data"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
