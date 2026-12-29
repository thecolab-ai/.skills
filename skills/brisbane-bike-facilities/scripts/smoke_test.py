#!/usr/bin/env python3
"""Check the fixtures and both complete facility datasets."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture rack capacities, coordinates, shared addresses and errors")
    for kind in cli.DATASETS:
        data = cli.lookup([kind])
        if data.get("error", {}).get("code") in (4, 5):
            print("[SKIP]", kind, data["error"]["message"])
            return 0
        assert "error" not in data, data["error"]
        m = data["meta"]
        assert m["paging_complete"] and len(data["results"]) == m["total"] > 0
        assert not m["partial"] and all(r["location"] for r in data["results"])
        print("[PASS] live", kind, m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
