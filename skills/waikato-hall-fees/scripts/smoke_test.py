#!/usr/bin/env python3
"""Check split terms offline and fetch one Hamilton hall."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/hall.html").read_text()


def fixture():
    stamp, rows, charges, skipped = cli.parse(PAGE, "orchard-park")
    assert not skipped and stamp.endswith("+12:00")
    assert [r["total_nzd"] for r in rows] == [3600, 7400, 9000]
    assert [c["cost_nzd"] for c in charges] == [310, 130]


def main():
    fixture()
    print("[PASS] fixture split contracts and separate charges")
    doc = cli.lookup(["college-hall"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        return 0 if skip else 1
    assert {r["weeks"] for r in doc["results"]} == {18, 37, 50}
    assert doc["meta"]["additional_charges"] and not doc["meta"]["partial"]
    print("[PASS] live College Hall", doc["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
