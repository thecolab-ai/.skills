#!/usr/bin/env python3
"""Check SmartHome Australia prices and option stock messages and a single live request."""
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


ITEM = "panel"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        assert doc["meta"]["stock_discrepancy"] and doc["meta"]["total"] == 2
        a, b = doc["results"]
        assert a["price"] == "449.00" and a["regular_price"] == "699.00"
        assert a["stock_message"] == "In stock" and b["stock_message"] == "Out of stock"
        assert b["options"]["attribute_pa_colour"] == "Black"


def main():
    fixture_checks()
    print("[PASS] fixture: option prices and availability")
    code, doc = run("shelly-1-mini-gen3-wi-fi-relay-switch")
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
