#!/usr/bin/env python3
"""Check Batteries Direct Australia and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/page.html").read_text()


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


ITEM = "27133"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run("product", ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        row, = doc["results"]
        assert row["price_aud"] == "12" and row["selling_unit"] == "2PC" and row["includes_gst"]
        assert row["specifications"]["Nominal Capacity"] == "230mAh" and "stock" not in row


def main():
    fixture_checks()
    print("[PASS] fixture: product IDs, GST and units")
    code, doc = run("search", "eneloop")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    print("[PASS] live", len(doc["results"]), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
