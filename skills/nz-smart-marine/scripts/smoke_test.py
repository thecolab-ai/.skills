#!/usr/bin/env python3
"""Exercise branch flags offline and verify one product live."""
from pathlib import Path
import cli

URL = cli.BASE + "/product/100/sample"
PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/stock.html").read_text()


def fixture():
    rows, meta = cli.parse(PAGE, URL)
    assert not meta["partial"] and meta["total"] == 4 and meta["variations"] == 2
    assert [r["availability"] for r in rows] == ["In Stock", "Low Stock", "Out of Stock", "In Stock"]
    assert all("Warehouse" not in r["store"] for r in rows)


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture three labels and hidden warehouse")
    data = cli.lookup([cli.BASE + "/product/28656/45l-waterproof-pfd-duffel-storage-dry-bag"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and data["meta"]["sku"]
    print("[PASS] live", data["meta"]["sku"], len(data["results"]), "store labels")
