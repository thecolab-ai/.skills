#!/usr/bin/env python3
"""Check both GST columns offline and one live price listing."""
from datetime import date
import json
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (ROOT / "toner.html").read_text()
SEARCH = json.loads((ROOT / "source-sample.json").read_text())


def fixture():
    item, = cli.suggestions(SEARCH, [])
    assert item["handle"] == "sample-toner"
    row = cli.product(PAGE, item["url"], date(2026, 12, 23))
    assert row["sku"] == "TN001" and row["inc_gst_nzd"] == "23.00"
    assert row["quantity_breaks"][-1] == dict(quantity="3+", inc_gst_nzd="11.50", ex_gst_nzd="10.00")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture quantity breaks and GST columns")
    data = cli.lookup(["product", "brother-tn2445-tn-2445-black-genuine-toner"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    row, = data["results"]
    assert row["sku"] and row["inc_gst_nzd"] and row["ex_gst_nzd"]
    print("[PASS] live", row["sku"], row["inc_gst_nzd"], row["ex_gst_nzd"])
