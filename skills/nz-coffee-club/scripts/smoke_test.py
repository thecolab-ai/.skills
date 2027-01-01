#!/usr/bin/env python3
"""Exercise offline menu widgets and one live desktop menu section."""
import re
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixtures():
    page = (FIXTURES / "menu.html").read_text(encoding="utf-8")

    def check(code, reply, section="classics", *args):
        with patch.object(cli, "fetch", side_effect=[reply]):
            doc = cli.lookup([section, *args, "--json"])
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["retrieved_at"].endswith("Z")
        return doc

    check(6, page.replace("<section", "<!--<section", 1).replace("</section>", "</section>-->", 1))
    doc = check(0, page)
    assert doc["meta"]["possibly_stale"] and doc["meta"]["section_total"] == 2
    assert doc["meta"]["latest_data"] == "2020-03-02T20:01:34+00:00"
    a, b = doc["results"]
    assert a == {"name": "First & Last", "price_nzd": "12"}
    assert b == {"name": "Second Example", "price_nzd": "14.50"}
    assert check(0, page, "classics", "--search", "LAST")["results"] == [a]
    for amount in ("", "TBC", "$0", "$12.345", "<del>$12</del>", "$12<sup>2</sup>", "$12 $13",
                   '<span style="text-decoration: line-through;">$12</span>',
                   '<span style="text-decoration-line: LINE-THROUGH">$12</span>'):
        damaged = page.replace("$12", amount)
        doc = check(0, damaged)
        assert doc["meta"]["partial"] and doc["meta"]["skipped"][0]["name"] == a["name"]
        assert doc["results"] == [b]
        check(6, damaged, "classics", "--search", "first")
    drinks = page.replace("classics", "hot-beverages")
    check(6, drinks, "hot-beverages")
    drinks = re.sub(r'<div class="elementor-widget-text-editor"[^>]*>\s*'
                        r'<div class="elementor-widget-container"><p>[^\n]*\$[^\n]+', "", drinks)
    assert check(0, drinks, "hot-beverages")["results"][0]["price_nzd"] is None
    check(2, page, "classics", "--search", "mobile")
    check(2, page, "other")
    for bad in ("", page[:-12], page.replace("2020", "2099"), page.replace("classics", "burgers"),
                page.replace("elementor-top-column", "other"), page.replace("</html>", '<a rel="next"></a></html>')):
        check(6, bad)
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    limited = check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture desktop names, prices, absent amounts and errors")
    doc = cli.lookup(["classics", "--json"])
    code = doc.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", doc["error"]["message"])
    elif code:
        print("[FAIL]", doc["error"]["message"])
        raise SystemExit(1)
    else:
        assert all(row["name"] and row["price_nzd"] for row in doc["results"])
        print("[PASS] live classics menu with NZD prices")
