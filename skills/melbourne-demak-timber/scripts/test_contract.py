#!/usr/bin/env python3
"""Offline catalogue identity, pagination and price checks."""
import json
import sys
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    damaged = PAGE.encode().replace(b"TPS20050", b"TPS\xff0050")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged, "text/html", cli.BASE)):
        partial = cli.lookup([])
    assert [r["sku"] for r in partial["results"]] == ["SuperWedge"]
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["position"] == 1
    invoke(final=cli.BASE.rstrip("/"))
    invoke(final=cli.SHOP, expected=6)
    invoke(final=cli.BASE, args=["--page", "2"], expected=6)
    for args in (["--page", "0"], ["--page", "x"], ["--sku", "missing"]):
        invoke(args=args, expected=2)
    for page in ("", PAGE[:-12], PAGE.replace("AUD", "USD"), PAGE.replace('rel="next"', 'rel="other"'),
                 PAGE.replace('page/2/', 'page/3/'), PAGE.replace("product_count=2", "product_count=3"),
                 PAGE.replace("</li>", "", 2), PAGE.replace("Retaining Walls", "Timber")):
        invoke(page, expected=6)
    invoke(args=["--page", "2"], expected=6)
    for broken in (PAGE.replace("57.60</bdi>", "58.60</bdi>"), PAGE.replace("2304", "2305"),
                   PAGE.replace("23.04</bdi>", "<del>23.04</del></bdi>"),
                   PAGE.replace('class="uom"', 'class="changed"', 1),
                   PAGE.replace("post-4894", "post-999"), PAGE.replace("TPS20050", "�"),
                   PAGE.replace('class="product-title"', 'class="other"', 1)):
        doc = invoke(broken)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["meta"]["skipped"][0]["position"] == 1 and doc["results"][0]["sku"] == "SuperWedge"
    assert not invoke(PAGE.replace("super-wedge/", "super-post-2/"))["meta"]["partial"]
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    invoke(missing, args=["--page", "999"], expected=2)
    invoke(cli.nzfetch.Blocked("403"), expected=4)
    invoke(cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="30"), expected=4)
    assert limited["error"]["retry_after"] == "30"


def check_empty():
    import re
    page = re.sub(r'<link rel="next".*?>|<nav .*?</nav>', "", PAGE, flags=re.S)
    page = re.sub(r'(<ul class="products [^>]+>).*?</ul>', r"\1</ul>", page, flags=re.S)
    empty = re.sub(r'"products":\[.*?\]', '"products":[]', page, flags=re.S)
    for bad in (page, empty, empty.replace("</ul>", "Unavailable</ul>"),
                empty.replace("</html>", "<a rel='next'></a></html>"),
                PAGE.replace('<li class="product ', '<div class="product ')):
        invoke(bad, expected=6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
