#!/usr/bin/env python3
"""Queensland SOI readings and one live request."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture rolling table and partial calendar year")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["source_total"] == 30
    print(f"[PASS] live SOI series through {rows[-1]['date']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
