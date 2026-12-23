#!/usr/bin/env python3
"""Check a trimmed pair of listings and two live product records."""
import json
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def fixture():
    village, _ = cli.variants("/products/", "sample-pram", SAMPLE["village"])
    kingdom, _ = cli.variants("/products/", "sample-pram-bundle", SAMPLE["kingdom"])
    cli.mark_codes(village, kingdom)
    assert [r["shared_barcode"] for r in village + kingdom] == [True, False, True, None]
    assert village[0]["barcode"].startswith("00")
    assert kingdom[0]["price_aud"] == "1099.99"
    assert kingdom[0]["title"].endswith("Bundle")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture barcode membership, missing code and bundle identity")
    result = cli.run(["compare", "bugaboo-cub-pram", "bugaboo-cub-pram"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    assert len({r["shop"] for r in result["results"]}) == 2
    assert all(r["price_aud"] for r in result["results"])
    print("[PASS] live variant prices from both shops")
