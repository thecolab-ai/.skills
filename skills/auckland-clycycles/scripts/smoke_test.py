#!/usr/bin/env python3
"""Check package links and per-brake qualifiers."""
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/menu.html").read_text(encoding="utf-8")
PACKAGES = {"Basic Service": 1, "Full Service": 2}
GROUPS = {"Adjustments": 1, "Fittings": 1}


def check_fixture():
    with patch.multiple(cli, PACKAGES=PACKAGES, GROUPS=GROUPS):
        rates, notes = cli.parse(PAGE)
    basic, full = rates["services"]
    assert basic["e_bike"] is None and full["e_bike"] == "E-Bikes $100"
    assert full["includes"][0] == "Everything in Basic Service"
    assert rates["labour"][1]["listing"].endswith("$15 (per brake)")
    assert len(notes["e_bike_scope"]) == 2


def main():
    check_fixture()
    print("[PASS] fixture unit labels and inclusions")
    result = cli.lookup(["labour", "--repair", "tyre"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    print(f"[PASS] live tyre matches {len(rows)} of {result['meta']['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
