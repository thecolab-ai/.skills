#!/usr/bin/env python3
"""Check reduced search results and one live model."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_text()
TERM = "MSZ-AP25"


def reply(page, url=cli.search_url(TERM, 1)):
    return page.encode(), "text/html", url


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*args, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.BASE)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["results"] == [] and doc["error"]["code"] == code
    return code, doc


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(PAGE)):
        code, doc = run(TERM)
    assert not code and doc["meta"]["total"] == 2 and doc["meta"]["complete"]
    a, b = doc["results"]
    assert a["cooling_kw"] == "2.5" and a["heating_kw"] == "3.2" and "1,105" in a["price_text_aud"]
    assert "Sydney" in b["categories"][0] and "1,929" in b["price_text_aud"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture prices, capacities, package")
    code, doc = run(TERM)
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif code or not any(r["price_text_aud"] for r in doc["results"]):
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", len(doc["results"]), "products")
