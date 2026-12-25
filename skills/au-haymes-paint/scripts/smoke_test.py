#!/usr/bin/env python3
"""Check Haymes product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "store.html").read_text()
LINKS = (FIXTURES / "stores.xml").read_text()
INDEX = ('<sitemapindex xmlns="http://' + cli.SITEMAP_NAMESPACE + '">'
         '<sitemap><loc>' + cli.LINKS + '</loc></sitemap></sitemapindex>')
SHOP = "haymes-paint-shop-ballarat-ballarat-central"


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
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[INDEX, LINKS, PAGE]):
        code, doc = run("search", "Ballarat")
        assert not code and doc["meta"]["store_links"] == 2 and doc["meta"]["paging_complete"]
        assert doc["results"][1]["slug"] == SHOP and doc["results"][0]["sitemap_modified"].endswith("+11:00")
        code, doc = run("hours", SHOP)
        assert not code and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert "VIC 3350" in row["address"] and row["click_collect_flag"]
        assert "Click & Collect" in row["tags"] and len(row["hours"]) == 7
        assert row["hours"]["Friday"] == "Closed (Holiday hours)"


def main():
    fixture_checks()
    print("[PASS] fixture: links, local hours, collection flag")
    code, doc = run("hours", "astleys-dubbo")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert "Dubbo" in doc["results"][0]["address"] and len(doc["results"][0]["hours"]) == 7
    print("[PASS] live Dubbo, seven weekday labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
