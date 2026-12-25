#!/usr/bin/env python3
"""Check a trimmed page and a live product."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text(encoding="utf-8")
SLUG = "sample-washer-test1"


def check_fixture():
    row = cli.parse(SAMPLE, cli.BASE + SLUG, date(2026, 12, 23))
    assert row["model"] == "TEST1" and row["price"] == "1200.00"
    assert row["specifications"]["Depth (Boxed/Packaged)"] == "640 mm"
    assert row["specifications"]["Depth"] == "600 mm"


def main():
    check_fixture()
    print("[PASS] fixture packaged and product depth")
    result = cli.lookup(["bosch-8kg-series-4-front-load-washing-machine-white-wan28288au"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    row, = result["results"]
    assert row["model"] == "WAN28288AU" and row["availability"] and row["specifications"]
    print("[PASS] live model, offer, availability and specifications")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
