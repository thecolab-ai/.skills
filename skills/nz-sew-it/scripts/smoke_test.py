#!/usr/bin/env python3
"""Check an option join offline, then one live search and one product."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
SEARCH = (FIX / "source-sample.json").read_text(encoding="utf-8")
PRODUCT = (FIX / "product.html").read_text(encoding="utf-8")
TODAY = datetime(2026, 12, 24)


def check_fixture():
    hits, info = cli.suggest(SEARCH)
    assert len(hits) == 2 and info["partial"]
    with patch.object(cli.nztime, "now", return_value=TODAY):
        rows, meta = cli.product(PRODUCT, hits[0]["url"])
    assert not meta["skipped"] and len(rows) == 2
    assert rows[0]["option"] == "Blue" and rows[0]["available_online"]
    assert rows[1]["sku"] == "C2" and not rows[1]["available_online"]
    assert rows[1]["price_nzd"] == "9.40" and rows[1]["price_valid_until"] == "2030-01-03"


def main():
    check_fixture()
    print("[PASS] fixture")
    for args in (["suggest", "needle"], ["product", "brother-2504d-4-thread-overlocker"]):
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", args[0], error["message"])
            return 0 if skip else 1
        assert result["results"] and len(result["results"]) == result["meta"]["returned"]
        print("[PASS] live", args[0], len(result["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
