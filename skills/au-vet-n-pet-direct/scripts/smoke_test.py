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
    assert rows[0]["handle"] == "sample-kibble"
    options = cli.variants(rows[0]["handle"], sample["detail"]["product"], sample["ajax"])
    assert [v["one_time_aud"] for v in options] == ["99.95", "80.00"]
    assert [v["storefront_available"] for v in options] == [True, False]
    assert [v["barcode"] for v in options] == ["0012345678905", None]
    assert options[0]["autoship"] == [dict(plan="Example Autoship", per_delivery_aud="97.95",
                                            frequencies=["Every 3 Weeks", "Every 5 Weeks"])]
    assert options[1]["autoship"][0]["per_delivery_aud"] == "78.40"
    assert options[0]["url"].endswith("?variant=22")


def main():
    check_fixture()
    print("[PASS] fixture prices and availability joined by variant ID")
    result = cli.lookup(["product", "hypro-ocean-fish"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["latest_data"] is None
    assert all(row["sku"] and row["updated_at"] is None for row in rows)
    assert rows[0]["autoship"][0]["frequencies"]
    print(f"[PASS] live product returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
