#!/usr/bin/env python3
"""Check displayed prices and one live Hyper Ride product."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
URL = cli.BASE + "/product/1001/sample"
PAGE = (ROOT / "page.html").read_text().replace("SAMPLE", (ROOT / "source-sample.json").read_text())


def fixture():
    rows, meta = cli.parse(PAGE, URL)
    assert not meta["partial"] and meta["total"] == 2
    assert rows[0]["price_nzd"] == "65.99" and rows[0]["was_nzd"] == "100.00"
    assert rows[0]["stock_label"].endswith("Our Network")
    assert rows[1]["was_nzd"] is None and rows[1]["stock_label"] == "Out of Stock"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture option pricing and stock messages")
    data = cli.lookup([cli.BASE + "/product/476697/troy-lee-designs-gp-pro-se4-helmet-headliner-black"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert any(r["price_nzd"] and r["stock_label"] for r in data["results"])
    print("[PASS] live", data["meta"]["title"], len(data["results"]), "options")
