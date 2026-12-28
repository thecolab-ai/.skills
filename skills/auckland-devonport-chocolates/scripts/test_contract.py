#!/usr/bin/env python3
"""Offline collection tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill
from smoke_test import fixtures

import cli
assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

from smoke_test import FEED, PAGE
from unittest.mock import patch
with patch.object(cli, "fetch_text", return_value=PAGE), patch.object(
        cli, "fetch_json", return_value=json.loads(FEED)):
    data = cli.lookup([])
    assert data["meta"]["latest_data"] is None
    assert all(o["updated_at"] is None for r in data["results"] for o in r["options"])


def check_empty():
    root = Path(__file__).parents[1] / "tests/fixtures"
    empty = (root / "empty.html").read_text()
    feed = (root / "empty-feed.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        def lookup(page, body, final=cli.FEED + "1"):
            fetch.side_effect = [(page.encode(), "text/html", cli.LIST), (body, "application/json", final)]
            return cli.lookup(["--json"])

        data = lookup(empty, feed)
        assert data["results"] == [] and "None listed" in data["meta"]["warning"]
        assert lookup('<link rel="alternate next" href="/more">' + empty, feed)["error"]["code"] == 6
        for link in ("<a href='/collections/all?page=2'>2</a>", '<a href="?page=2">Next</a>'):
            paged = empty.replace("</html>", link + "</html>")
            assert lookup(paged, feed).get("error", {}).get("code") == 6
        assert lookup(empty, feed, cli.FEED + "99")["error"]["code"] == 6
        for bad in (FEED.encode(), b'{"products":[],"errors":["down"]}', b"", b"Unavailable"):
            assert lookup(empty, bad)["error"]["code"] == 6
        assert lookup(empty.replace("No products", "Unavailable"), feed)["error"]["code"] == 6
        damaged = PAGE.replace("/products/sample-bars", "/products/other")
        fetch.side_effect = [(damaged.encode(), "", cli.LIST), (FEED.encode(), "", cli.FEED + "1")]
        assert cli.lookup(["--title", "BARS"])["error"]["code"] == 6


def check_redirects():
    url = cli.LIST + "?page=2"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", cli.LIST + "/?page=2")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.LIST)
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    report["checks"].append("retail_prices")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
