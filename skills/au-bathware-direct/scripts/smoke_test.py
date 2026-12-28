#!/usr/bin/env python3
"""Check Bathware Direct listings and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/sale.html").read_text()


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.ROOT)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


def fixture_checks():
    with patch.object(cli, "fetch", return_value=PAGE):
        code, doc = run()
        assert not code and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert row["brand"] == "Nero" and row["price_aud"] == "339.00" and row["from_price"]
        assert row["regular_aud"] == "616.00" and row["stock_label"] == "In stock"
        assert doc["meta"]["total"] == 1 and doc["meta"]["all_results_returned"]


def main():
    fixture_checks()
    print("[PASS] fixture: sale price qualifier, regular price and stock")
    code, doc = run()
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"] and doc["meta"]["returned"] == len(doc["results"])
    print("[PASS] live", len(doc["results"]), "of", doc["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
