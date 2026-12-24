#!/usr/bin/env python3
"""Exercise the multi-option sample, then request one small collection."""
from datetime import datetime
import json
from pathlib import Path

import cli


def sample():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    return json.loads(path.read_text())["products"]


def fixture():
    rows, skipped = cli.parse(sample(), datetime.fromisoformat("2026-12-23T14:00:00+00:00"))
    assert not skipped and len(rows) == 2
    assert [(r["option"], r["price_nzd"], r["available_online"]) for r in rows] == [
        ("3L", "49.90", True), ("9L", "72.90", False)]
    assert rows[1]["url"].endswith("?variant=62147635970207")


def main():
    fixture()
    print("[PASS] fixture: drinker options, prices and availability")
    data = cli.lookup(["nesting"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return error["code"]
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"], meta["skipped"]
    assert len(data["results"]) == meta["verified_options"] > 0
    assert any(r["price_nzd"] for r in data["results"])
    print("[PASS] live nesting", meta["returned"], "options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
