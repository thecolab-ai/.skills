#!/usr/bin/env python3
"""Check a trimmed response offline and one retail search live."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["code", "84-00000", "--json"]


def check_fixture():
    doc = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli.nzfetch, "fetch_json", return_value=doc):
        data = cli.request(ARGS)
        assert data["meta"]["total"] == 1 and data["meta"]["paging_complete"]
        row, = data["results"]
        assert row["name"] == "Sample – 6 x 330mL" and row["url"].endswith("/example/")
        assert row["price_aud"] == "0.45" and row["regular_price_aud"] == "1.25"
        assert not row["listed_in_stock"] and row["on_sale"]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: title, unit, prices and stock")
    data = cli.request(["search", "tonic", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    assert any("tonic" in r["name"].casefold() for r in data["results"])
    print("[PASS] live", data["meta"]["returned"], "tonic search listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
