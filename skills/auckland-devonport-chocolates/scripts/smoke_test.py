#!/usr/bin/env python3
"""Check reduced shop responses, then verify the public collection."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (ROOT / "cards.html").read_text()
FEED = (ROOT / "products.json").read_text()


def fixtures():
    def run(args=(), page=PAGE, feed=FEED, code=0, error=None):
        with patch.object(cli, "fetch_text", side_effect=error or ([page] if isinstance(page, str) else page)), \
                patch.object(cli, "fetch_json", return_value=json.loads(feed)):
            data = cli.lookup([*args, "--json"])
        assert data.get("error", {}).get("code", 0) == code, data
        assert data["meta"]["source_url"] == cli.LIST and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"]
        return data

    full = run()
    bars, gift = full["results"]
    assert full["meta"]["listed"] == 2 and not full["meta"]["partial"]
    assert gift["sold_out"] and gift["options"][0]["option"] is None
    assert bars["displayed_nzd"] == "10.00" and not bars["options"][1]["online_available"]
    assert run(["--title", "BARS"])["results"] == [bars]
    assert run(["--title", "other"])["meta"]["match"] == "no match"
    run(["--title", " "], code=2)
    first, second = PAGE.split("</product-card>", 1)
    first = first.replace("<html>", '<html><link rel="next" href="/collections/all?page=2">') + "</product-card></product-list></html>"
    second = PAGE[:PAGE.index("<product-card ")].replace('/all"', '/all?page=2"') + second
    assert run(page=[first, second])["results"] == full["results"]
    for bad in ["", PAGE[:-8], PAGE.replace("2 products", "3 products"),
                first.replace("?page=2", "?page=3"), [first, PAGE], [first, second.replace("2 products", "4 products")]]:
        run(page=bad, code=6)
    for before, after in [("$10.00", "$1.00"), ("$10.00", "<s>$10.00</s>"), ("<sale-price ", "<sale-price hidden "),
                          ("/products/sample-bars", "/products/other"), ("product-title", "changed")]:
        data = run(page=PAGE.replace(before, after, 1))
        assert data["results"] == [gift] and data["meta"]["skipped"] == ["sample-bars"]
    for before, after in [("20.00", "0.00"), ("20.00", "20.0"), ("20.00", "-2.00"), ("false", "true"),
                          ("false", "null")]:
        data = run(feed=FEED.replace(before, after, 1))
        assert data["results"] == [bars] and data["meta"]["skipped_count"] == 1
    run(error=cli.nzfetch.Blocked("403"), code=4)
    run(error=cli.nzfetch.FetchError("timeout"), code=5)
    assert run(error=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)["error"]["retry_after"] == "20"
    data = run(feed=FEED.replace('"White"', 'null'))
    assert data["meta"]["partial"] and data["results"][0]["options"] == bars["options"][:1]
    assert data["meta"]["skipped"] == ["sample-bars option 2"]


if __name__ == "__main__":
    fixtures()
    data = cli.lookup([])
    assert data["results"], data.get("error")
    print("[PASS] Retail collection", data["meta"]["listed"], "skipped", data["meta"]["skipped_count"])
