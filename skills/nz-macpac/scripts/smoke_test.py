#!/usr/bin/env python3
"""Check offer labels offline and a single live product grid."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/grid.html").read_text(encoding="utf-8")


def fixtures():
    (first, last), m = cli.parse(PAGE, 1)
    assert m["total"] == 2 and not m["partial"] and m["paging_complete"]
    assert first["label"] == "Members" and first["displayed_price"] == "NZ$1,099.00"
    assert last["item_number"] == "100222-CLEARANCE" and last["label"] == "Now"
    assert last["displayed_price"] == "NZ$29.00 - NZ$37.00"


def main():
    fixtures()
    print("[PASS] fixture member price and clearance range")
    doc = cli.lookup(["tent"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    assert 0 < len(doc["results"]) <= doc["meta"]["total"]
    assert all(r["displayed_price"].startswith("NZ$") and r["name"] for r in doc["results"])
    print("[PASS] live listings", len(doc["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
