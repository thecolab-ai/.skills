#!/usr/bin/env python3
"""Verify fixtures before checking both live sources."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture rate tables, effective dates and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] == 4
    assert all(r["effective_from"] == data["meta"]["notice"]["latest_data"] for r in rows)
    print("[PASS] live Treasury rates and notice agree", rows[0]["effective_from"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
