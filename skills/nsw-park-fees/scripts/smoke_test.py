#!/usr/bin/env python3
"""NSW motor vehicle fee list and one live request."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture precincts, seasons, under review and name filter")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] > 0
    assert all(r["fee_lines"] for r in rows)
    print(f"[PASS] live {len(rows)} fee listings, first {rows[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
