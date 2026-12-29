#!/usr/bin/env python3
"""Offline parsing and a single live listing."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "mixer.html").read_text()
SEARCH = ["search", "OL112-CH", "--limit", "1"]
PRODUCT = ["product", "ollie-tall-basin-mixer-lead-free-chrome"]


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
    with patch.object(cli.nzfetch, "fetch_json", return_value=SAMPLE), patch.object(
            cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(SEARCH)
        assert not code and doc["meta"]["total"] is None and not doc["meta"]["complete"]
        assert doc["results"][0]["handle"] == PRODUCT[1]
        code, doc = run(PRODUCT)
        assert not code and doc["meta"]["latest_data"] is None and doc["meta"]["returned"] == 1
        row, = doc["results"]
        assert row["price_aud"] == "79.00" and row["regular_price_aud"] == "199.00"
        assert row["sku"] == "OL112-CH" and row["specifications"]["SIZE"] == "243mm"
        assert row["specifications"]["LITRES PER MINUTE"] == "4.5 l/min"


def main():
    fixture_checks()
    print("[PASS] fixture: product search, sale and specifications")
    code, doc = run(["product", "duracrete-concrete-bench-mount-basin-sand"])
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    row, = doc["results"]
    assert row["price_aud"] and row["sku"] == row["specifications"]["PRODUCT CODE"]
    print("[PASS] live", row["sku"], "AUD", row["price_aud"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
