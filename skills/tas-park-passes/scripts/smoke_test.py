#!/usr/bin/env python3
"""Tasmania pass list and one live request."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture concessions, headings, inclusions and filter")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] > 0
    assert all(r["prices"] for r in rows)
    print(f"[PASS] live {len(rows)} tables, first {rows[0]}, icon family {rows[1]['prices'][-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
