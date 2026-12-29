#!/usr/bin/env python3
"""Check Lounge Lovers prices and a single live request."""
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


ITEM = "sofa-beds"


def fixture_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM, "--page", "2")
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["partial"] and doc["meta"]["paging_complete"]
        first, second = doc["results"]
        assert first["original_aud"] == 1999 and first["displayed_aud"] == 999
        assert first["advertised_checkout_aud"] is None
        assert second["displayed_aud"] == 1399 and second["advertised_checkout_aud"] == 799


def main():
    fixture_checks()
    print("[PASS] fixture: sale and checkout labels")
    code, doc = run("sofas-lounges/2-seat-sofas")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    print("[PASS] live", doc["meta"]["category"], len(doc["results"]), "products")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
