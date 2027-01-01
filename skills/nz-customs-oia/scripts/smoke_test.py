#!/usr/bin/env python3
"""Check local searches and the live Joint Border Management System archive."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture totals, title, summary and limit")
    out = cli.run(["jbms", "--limit", "1"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    row, = out["results"]
    meta = out["meta"]
    assert row["published"] == meta["latest_data"] and meta["total"] == meta["matched"]
    print("[PASS] live JBMS", meta["total"], "documents through", row["published"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
