#!/usr/bin/env python3
"""Check option matching offline and read the Milford catalogue."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8")


def fixture():
    items = json.loads(SAMPLE)
    rows, skipped = cli.parse(items[:2], items[2:][::-1])
    assert not skipped
    assert [r["price_nzd"] for r in rows] == ["9.05", "18.99", "12.00"]
    assert rows[0]["option"] == "Size: Half" and rows[0]["is_on_backorder"]
    assert not rows[2]["is_in_stock"] and rows[2]["price_label"].endswith("/ pack")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        meta = data["meta"]
        assert meta["paging_complete"] and meta["total"] == len(data["results"]) > 0
        print("[PASS]", meta["products"], "products", meta["variations"], "options", meta["skipped_count"], "skipped")
