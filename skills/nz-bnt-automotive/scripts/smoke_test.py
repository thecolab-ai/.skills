#!/usr/bin/env python3
"""Check BNT locator markup offline and fetch the unfiltered feed once."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def check_fixture():
    row, = cli.parse(SAMPLE)
    assert row["address"] == "1 Sample Lane Example 0123 New Zealand"
    assert row["hours"] == "Mon-Fri: 8am - 5pm Saturdays: Operating from another branch"
    assert row["phone"] == "09 000 0000"


def main():
    check_fixture()
    print("[PASS] fixture address, hours and phone")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert any("BNT" in r["name"] for r in data["results"])
    print("[PASS] live BNT locator", len(data["results"]), "stores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
