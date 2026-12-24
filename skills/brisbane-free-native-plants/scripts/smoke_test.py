#!/usr/bin/env python3
"""Check the fixture and one unfiltered live plant list."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture species, wildlife, sizes and failures")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data and not data["meta"]["partial"], data["meta"]
    assert len(data["results"]) == data["meta"]["total"] and data["meta"]["paging_complete"]
    print("[PASS] live plant entries", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
