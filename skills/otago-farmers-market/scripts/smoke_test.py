#!/usr/bin/env python3
"""Check category and vendor parsing then read one category."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (ROOT / "categories.html").read_text(encoding="utf-8")
BATCH = json.loads((ROOT / "vendors.json").read_text(encoding="utf-8"))


def check_fixture():
    labels = cli.categories(PAGE)
    assert [r["category"] for r in labels] == ["Plant Based", "Shop online & deliveries"]
    rows, pages = cli.vendor_page(BATCH, "/vendors?tags=63", 1)
    assert pages == 1 and rows == [{"vendor": "Example & Orchard", "url": cli.URL + "/example-orchard"}]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: tags, profile URL and vendor")
    try:
        data = cli.lookup("Vegetables")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) > 0
        assert data["meta"]["paging_complete"] and data["meta"]["category"] == "Vegetables"
        print("[PASS] live vegetables", data["meta"]["total"], data["results"][0]["vendor"],
              data["results"][-1]["vendor"])
