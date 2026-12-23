#!/usr/bin/env python3
"""Check offline fixtures, then follow one public register result."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture register cards, notice dates, filters and failures")
    args = ["search", "--suburb", "Te Aro"]
    for command in ("search", "notice"):
        out = cli.run(args)
        if "error" in out:
            error = out["error"]
            skip = error["code"] in (4, 5)
            print(f"[{'SKIP' if skip else 'FAIL'}] {command}: {error['message']}")
            return 0 if skip else 1
        rows = out["results"]
        assert rows and out["meta"]["total"] == len(rows)
        if command == "search":
            assert rows[0]["address"]
            args = ["notice", rows[0]["building_id"]]
        else:
            assert rows[0]["building_id"] == args[1] and rows[0]["notice_date"]
        print(f"[PASS] live {command} returned {len(rows)} record(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
