#!/usr/bin/env python3
"""Offline parsing and a single live listing."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
SEARCH = ["search", "vanity", "--limit", "1"]
PRODUCT = ["product", "example-vanity"]


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv + ["--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.SITE)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc



SAMPLE = json.loads((FIXTURES / "source-sample.json").read_text())


def fixture_checks():
    with patch.object(cli, "fetch_json", side_effect=[SAMPLE, SAMPLE, SAMPLE["ajax"]]):
        code, doc = run(SEARCH)
        assert not code and doc["meta"]["total"] is None and not doc["meta"]["complete"]
        assert doc["results"][0]["handle"] == PRODUCT[1]
        code, doc = run(PRODUCT)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["returned"] == doc["meta"]["total"] == 2
        small, large = doc["results"]
        assert small["price_aud"] == "550.50" and small["compare_at_aud"] == "600.00"
        assert small["sku"] == "TEST-1" and small["options"] == {"Size": "600mm"}
        assert large["sku"] is None and large["compare_at_aud"] is None
        assert large["price_aud"] == "650.00" and large["url"].endswith("?variant=12")


def main():
    fixture_checks()
    print("[PASS] fixture: search, variant options, prices and comparison fields")
    code, doc = run(["product", "timberline-swift-wall-hung-vanity-with-ceramic-top"])
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"] and all(r["price_aud"] and r["options"] for r in doc["results"])
    print("[PASS] live", doc["meta"]["returned"], "vanity options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
