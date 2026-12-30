#!/usr/bin/env python3
"""Check units and a live filament search."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/product.json").read_text())


def check_fixture():
    row = cli.product(SAMPLE)
    assert row["price_nzd_ex_gst"] == "23.10" and row["availability"] == "in-stock"
    assert row["name"] == "PLA+ 1.75mm – Example"


def main():
    check_fixture()
    print("[PASS] fixture currency and stock label")
    result = cli.lookup(["pla"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and any("pla" in r["name"].lower() for r in rows)
    print("[PASS] live pla", len(rows), "next", result["meta"]["next_page"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
