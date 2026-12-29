#!/usr/bin/env python3
"""Check reduced rate cards and one live Small Hire category."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/lawn.html").read_text()
INDEX = (f'<html><link rel="canonical" href="{cli.ROOT}" />'
         f'<a href="{cli.ROOT}lawn-care/"> <mark class="count">3 products</mark></a></html>')


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*args, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.ROOT)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["results"] == [] and doc["error"]["code"] == code
    return code, doc


def fixture_checks():
    with patch.object(cli, "fetch", side_effect=[INDEX, PAGE]):
        code, doc = run("lawn-care")
    assert not code and doc["meta"]["complete"] and doc["meta"]["total"] == 3
    a, b, c = doc["results"]
    assert a["name"] == "Lawn Aerator" and "4 Hours - $145.00" in a["rates_text"]
    assert b["rates_text"] == "POA" and b["product_url"].endswith("dakota-410/")
    assert "Weekend - $495.00*" in c["rates_text"] and "NOT included" in c["rates_text"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture rates, POA, weekend exclusion")
    code, doc = run("lawn-care")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif code or not doc["meta"]["complete"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", len(doc["results"]), "items")
