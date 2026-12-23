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
    assert rows[0]["min_nzd"] == "80.00"
    options = cli.variants(rows[0]["handle"], sample["detail"]["product"], sample["ajax"])
    assert [v["price_nzd"] for v in options] == ["99.95", "80.00"]
    assert [v["available_online"] for v in options] == [True, False]
    assert options[0]["size"] == "8USM" and options[0]["width"] == "Standard (D)"
    assert options[0]["url"].endswith("?variant=22")


def main():
    check_fixture()
    print("[PASS] fixture prices and availability joined by variant ID")
    command = ["search", "gel-kayano"]
    for action in ("search", "product"):
        result = cli.lookup(command)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", action, error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        assert rows and result["meta"]["returned"] == len(rows)
        if action == "search":
            assert len(rows) <= cli.LIMIT and rows[0]["handle"]
            command = ["product", rows[0]["handle"]]
        else:
            assert rows[0]["sku"] and result["meta"]["latest_data"]
        print(f"[PASS] live {action} returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
