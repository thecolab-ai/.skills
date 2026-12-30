#!/usr/bin/env python3
"""Algal site labels and one live lookup."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture timestamps, latest values, missing data and site selection")
    data = cli.lookup(["--site", "Hume"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["returned"] and (rows or data["meta"]["map_sites"] == 0)
    assert all(r["map_label"] in cli.LABELS.values() for r in rows)
    print(f"[PASS] live Hume search matched {len(rows)} map sites")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
