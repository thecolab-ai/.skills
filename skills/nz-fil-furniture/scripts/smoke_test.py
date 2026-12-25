#!/usr/bin/env python3
"""Check FIL listing fields and a small live query."""
import json
from pathlib import Path
import time
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = json.loads((FIXTURES / "source-sample.json").read_text())
PAGE["headers"]["Last-Modified"] = int(time.time()) - 3600


def check_fixture():
    rows, meta = cli.parse(PAGE, 1)
    assert meta["total"] == 2 and not meta["partial"] and meta["paging_complete"]
    assert rows[0]["listing_price_nzd_incl_gst"] == "300.00"
    assert rows[0]["condition"] == ["Pre-owned"] and rows[0]["stock_label"] == "7 in stock"
    assert rows[1]["location"] == ["Auckland", "Wellington"]
    assert rows[1]["condition"] is None and rows[1]["sku"] is None
    assert rows[1]["stock_label"] == "Available on back-order"


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["chair"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live products", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
