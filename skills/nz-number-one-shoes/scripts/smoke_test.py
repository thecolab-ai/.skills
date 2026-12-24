#!/usr/bin/env python3
"""Verify trimmed storefront data then check one page live."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(data):
    return "<html><script>window.category = {\n    ..." + json.dumps(data) + "};</script></html>"


def fixture():
    (row,), total, more = cli.parse(page(SAMPLE), "school", 2)
    assert total == 2 and not more
    assert row["price_nzd"] == "79.99"
    assert row["sale_end"] == "2027-01-04 23:58:59"
    assert row["url"] == cli.BASE + "/sample-school-sandals-black"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture sale and pagination")
    data = cli.lookup(["school shoes"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and all(r["price_nzd"] and r["title"] for r in data["results"])
    print("[PASS] live school shoes", len(data["results"]), "of", data["meta"]["total"])
