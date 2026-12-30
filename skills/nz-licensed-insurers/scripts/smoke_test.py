#!/usr/bin/env python3
"""Check a trimmed fixture and the live RBNZ register."""
from test_contract import check_fixture
from cli import lookup, MIN_ROWS


def main():
    check_fixture()
    print("[PASS] fixture ratings, markers and failures")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] >= MIN_ROWS
    assert all(len(r["ratings"]) == 3 and len(r["exemptions"]) == 5 for r in data["results"])
    print("[PASS] live RBNZ register", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
