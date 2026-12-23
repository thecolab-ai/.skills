#!/usr/bin/env python3
"""Check Early Settler product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from datetime import date
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text()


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


ITEM = "sofa"


def fixture_checks():
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["price_aud"] == "1499.00" and doc["meta"]["sku"] == "90025458"
        assert doc["meta"]["assembly_details"] == "People required: 2"
        assert doc["results"][3]["value"] == "244 CM x 106 CM x 75 CM"
        assert doc["meta"]["declared_cartons"] == "1" and doc["meta"]["carton_rows"] == 1


def main():
    fixture_checks()
    print("[PASS] fixture: price and cartons")
    code, doc = run("hendrix-bedside-table")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["price_aud"] and doc["results"]
    print("[PASS] live Hendrix", doc["meta"]["price_aud"], "AUD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
