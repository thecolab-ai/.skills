#!/usr/bin/env python3
"""Check SunshowerOnline irrigation prices and a single live request."""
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


ITEM = "clamps"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        a, b = doc["results"]
        assert doc["meta"]["total"] == 2 and a["price"] == "0.43" and not a["metadata_price_differs"]
        assert b["sku"] == "B/100" and b["price"] == "38.61" and b["crossed_out"] == "42.90"
        assert b["metadata_price_differs"] and b["availability"] == "Available in 1-3 Days"


def main():
    fixture_checks()
    print("[PASS] fixture: irrigation pack pricing")
    code, doc = run("antelco-poly-directors")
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
