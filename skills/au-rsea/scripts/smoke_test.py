#!/usr/bin/env python3
"""Check RSEA product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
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


MAP = (Path(__file__).resolve().parents[1] / "tests/fixtures/sitemap.xml").read_text()
ITEM = "hardware/electrical/torch"


def reply(page, url=cli.ROOT + ITEM):
    return page.encode(), "text/html", url


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(PAGE)) as fetch:
        code, doc = run("product", ITEM)
        assert not code and doc["meta"]["latest_data"] is None
        row = doc["results"][0]
        assert row["price_aud"] == "5.00" and row["was_aud"] == "29.95" and row["sku"] == "COMP0834"
        fetch.return_value = reply(MAP, cli.INDEX)
        code, doc = run("search", "Cable ties")
        assert not code and doc["meta"]["total_links"] == 5 and len(doc["results"]) == 2
        assert doc["meta"]["total"] == 2 and doc["meta"]["paging_complete"]


def main():
    fixture_checks()
    print("[PASS] fixture: RSEA links and prices")
    code, doc = run("product", "hardware/tools/diplomat-blades-safety-knife-spring-loaded-right-handed-a33")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"][0]["sku"] == "898500"
    print("[PASS] live 898500", doc["results"][0]["price_aud"], "AUD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
