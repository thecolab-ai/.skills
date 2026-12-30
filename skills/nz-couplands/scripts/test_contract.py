#!/usr/bin/env python3
"""Check repository contracts and run the offline Coupland’s fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path

from unittest.mock import patch

import cli
from smoke_test import FIXTURES, fixtures
from contract_test import audit_skill


def check_empty_results():
    page = (FIXTURES / "products.html").read_text()
    empty = page[:page.index('<div class="col-lg-4')] + page[page.index("</section>"):]
    with patch.object(cli, "fetch", return_value=empty):
        assert cli.lookup(["test"])["error"]["code"] == 6
    for bad in (page.replace("col-lg-4", "other"), empty.replace("</section>", "Unavailable</section>"),
                empty.replace("</section>", "<a rel='next'></a></section>")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.lookup(["test"])["error"]["code"] == 6
    bread = empty.replace("/test/", "/bread/").replace("</html>", '<ul class="dd-menu"></ul></html>')
    with patch.object(cli, "fetch", return_value=bread):
        assert cli.lookup(["bread"])["error"]["code"] == 6


def check_redirects():
    page = (FIXTURES / "products.html").read_bytes()
    for final, code in ((cli.ROOT + "test", 0), (cli.ROOT, 6)):
        reply = page.replace((cli.ROOT + "test/").encode(), final.encode()) if not code else page
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(reply, "text/html", final)):
            assert cli.lookup(["test"]).get("error", {}).get("code", 0) == code


def check_range_search():
    root = (FIXTURES / "categories.html").read_text().replace("/our-foods/", "/our-foods/bread/")
    bread = cli.ROOT + "bread/"
    menu = (f'<ul class="dd-menu"><li><a href="{bread}other/">Other</a></li>'
            f'<li><a href="{bread}our-grain/">Soft &amp; light</a></li></ul>')
    tile = (f'<div class="col-md-4 col-sm-12 pb-3"><a href="{bread}our-grain/" '
            'class="bg-image font-white category-image">Find out more</a>'
            '<h5 class="pb-1 px-2">Our Grāin</h5><h5>Another heading</h5>'
            f'<a href="{bread}our-grain/" class="btn-block-orange">View range</a></div>'
            '<div class="row-small centered"><h5 class="pb-1 px-2">Other</h5>'
            f'<a href="{bread}other/" class="btn-block-orange">View more</a></div>')
    with patch.object(cli, "fetch", return_value=root.replace("</html>", menu + tile + "</html>")):
        row, = cli.lookup(["bread", "--search", "our–grain"])["results"]
        assert row["range_name"] == "Our Grāin" and row["name"] == "Soft & light"
        assert row["path"] == "bread/our-grain"
        assert cli.lookup(["bread", "--search", "soft and light"])["results"] == [row]
        other, = cli.lookup(["bread", "--search", "Other"])["results"]
        assert "range_name" not in other
        with redirect_stdout(StringIO()) as output:
            assert cli.main(["bread"]) == 0
        assert "Our Grāin (Soft & light)" in output.getvalue()
    products = (FIXTURES / "products.html").read_text()
    with patch.object(cli, "fetch", return_value=products):
        for term in ("one and two 4 pack", "4–pack", "4 pk", "4pk"):
            item, = cli.lookup(["test", "--search", term])["results"]
            assert item["name"] == "One & Two 4pk" and item["price_nzd"] == "8.12"
    with patch.object(cli, "fetch", return_value=products.replace("4pk", "14pk")):
        assert cli.lookup(["test", "--search", "4pk"])["error"]["code"] == 2
    odd = products.replace("Single Test", "Candy Stripe").replace("4pk", "14 pack")
    with patch.object(cli, "fetch", return_value=odd):
        def names(term):
            return [r["name"] for r in cli.lookup(["test", "--search", term])["results"]]

        assert names("and") == ["One & Two 14 pack", "Candy Stripe"]
        assert names("pack") == ["One & Two 14 pack"]
        assert names("4 pack") == []


if __name__ == "__main__":
    check_range_search()
    check_redirects()
    check_empty_results()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("categories, prices and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
