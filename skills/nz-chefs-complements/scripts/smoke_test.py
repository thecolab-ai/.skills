#!/usr/bin/env python3
"""Check a trimmed page and one live kitchenware query."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixture():
    rows, info = cli.parse(SAMPLE, 2, False)
    assert info["paging_complete"] and info["total"] == 7
    first, second = rows
    assert first["price_nzd"] == "$95.00" and first["struck_out_nzd"] == "$120.00"
    assert first["stock"] == "available-on-backorder"
    assert second["price_nzd"] == "$10.00 – $20.00" and second["sku"] is None


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture promotion, backorder and range")
    data = cli.lookup(["ladle"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and any(r["price_nzd"] for r in data["results"])
    print("[PASS] live ladle", len(data["results"]), "of", data["meta"]["total"])
