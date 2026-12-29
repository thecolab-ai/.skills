#!/usr/bin/env python3
"""Fixture assertions followed by a bounded storefront check."""
import json
from pathlib import Path

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    return json.loads(path.read_text(encoding="utf-8"))


def page():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/pickup.html"
    return path.read_text(encoding="utf-8")


def check_fixture():
    sample = fixture()
    product = cli.suggestions(sample["search"])[0]
    options = cli.variants(product["handle"], sample["detail"]["product"])
    assert [v["variant_id"] for v in options] == ["12", "13"]
    rows = cli.branches(page(), options[0])
    assert len(rows) == 2 and rows[0]["pickup"].startswith("NOT AVAILABLE")
    assert rows[1]["pickup"] == "IN STOCK FOR CLICK & COLLECT"


def main():
    check_fixture()
    print("[PASS] fixture size and branch labels")
    result = cli.lookup(["pickup", "mens-asics-gel-nimbus-29-1011c302-400", "53626312491284"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    assert rows[0]["pickup"] and result["meta"]["variant"]["variant_id"] == "53626312491284"
    print(f"[PASS] live product returned {len(rows)} branch labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
