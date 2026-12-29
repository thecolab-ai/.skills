#!/usr/bin/env python3
"""Fixture assertions followed by a bounded storefront check."""
import json
from pathlib import Path

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    return json.loads(path.read_text(encoding="utf-8"))


def check_fixture():
    sample = fixture()
    rows = cli.suggestions(sample["search"])
    assert rows[0]["min_aud"] == "80.00"
    options = cli.variants(rows[0]["handle"], sample["detail"]["product"], sample["ajax"])
    assert [v["price_aud"] for v in options] == ["99.95", "80.00"]
    assert [v["storefront_available"] for v in options] == [True, False]
    assert [v["barcode"] for v in options] == ["0012345678905", None]
    assert options[0]["url"].endswith("?variant=22")


def main():
    check_fixture()
    print("[PASS] fixture prices and availability joined by variant ID")
    result = cli.lookup(["product", "bello-australian-animal-puzzle"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    assert rows[0]["sku"] and result["meta"]["latest_data"] is None
    print(f"[PASS] live product returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
