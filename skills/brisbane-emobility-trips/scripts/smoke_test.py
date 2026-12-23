#!/usr/bin/env python3
"""Verify fixtures and current trip series."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture months, trip counts and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data["error"]
    m = data["meta"]
    assert m["paging_complete"] and not m["partial"] and len(data["results"]) == m["total"] > 0
    print("[PASS] live monthly records", m["total"], "through", m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
