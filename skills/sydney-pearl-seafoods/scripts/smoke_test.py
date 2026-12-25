#!/usr/bin/env python3
"""Verify pack pricing offline and look up a seafood title live."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["Prawn", "--json"]


def check_fixture():
    doc = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli.nzfetch, "fetch_json", return_value=doc):
        data = cli.request(ARGS)
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["total_variants"] == 2
        a, b = data["results"]
        assert a["price_aud"] == "11.00" and a["pack"] == "Medium / 1kg"
        assert b["price_aud"] == "28.50" and b["listed_available"] is False
        assert b["url"].endswith("/sample-prawns?variant=23")
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: price, pack, available flag and link")
    data = cli.request(["salmon", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    assert all("salmon" in r["product"].casefold() for r in data["results"])
    print("[PASS] live", data["meta"]["returned"], "salmon variants")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
