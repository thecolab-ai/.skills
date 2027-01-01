#!/usr/bin/env python3
"""Check repository contracts and run the offline TANK fixtures."""
import cli
from contextlib import redirect_stdout
import io
from unittest.mock import patch
import json
from pathlib import Path

from smoke_test import fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    listing = (Path(__file__).resolve().parents[1] / "tests/fixtures/menu.html").read_text()
    with patch.object(cli, "fetch", return_value=listing.replace("</html>", '<a href="?p=2" rel = "nofollow next">2</a></html>')):
        assert cli.lookup(["smoothie"]).get("error", {}).get("code") == 6
    detail = (Path(__file__).resolve().parents[1] / "tests/fixtures/detail.html").read_text()
    detail = detail.replace("</h1>", '</h1><p class="paragraph">Pear &amp; apple</p>')
    query = ["smoothie", "--product", "“Rēd – & White”"]
    with patch.object(cli, "fetch", side_effect=[listing, detail]) as fetch:
        item, = cli.lookup(query)["results"]
        assert item["description"] == "Pear & apple" and item["slug"] == "red-test"
        assert fetch.call_args.args == (cli.BASE + "/product/red-test",)
    with patch.object(cli, "fetch", side_effect=[listing, detail]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(query) == 0 and "Pear & apple" in out.getvalue()
    with patch.object(cli, "fetch", return_value=listing) as fetch:
        assert cli.lookup(["smoothie", "--product", " — "])["error"]["code"] == 2
        fetch.assert_not_called()
    with patch.object(cli, "fetch", side_effect=[listing, detail + detail.replace("Pear", "Peach")]):
        doc = cli.lookup(["smoothie", "--product", "RED–TEST"])
        assert doc["results"][0]["description"] is None and "Conflicting" in doc["meta"]["note"]
    with patch.object(cli, "fetch", return_value=listing.replace("Blue Test", "Red &amp; White")):
        assert "Ambiguous" in cli.lookup(query)["error"]["message"]
    with patch.object(cli, "fetch", side_effect=[listing.replace("Red &amp; White", "Rēd &amp; White"), detail]):
        assert cli.lookup(["smoothie", "--product", "red-test"])["results"]
    food = detail.replace("Mini $1.00", "Wrap $4.50").replace("Half&nbsp;$2.00", "").replace("Full $3.50", "")
    wrap = listing.replace("Menu - Tank", "Wrap - Tank").replace(
        "</a></div>", '</a><div class="quick-view-description">$5.00 NZD<h3>Rēd &amp; White</h3></div></div>', 1)
    with patch.object(cli, "fetch", side_effect=[wrap, food]):
        assert "disagrees" in cli.lookup(["wrap", *query[1:]])["meta"]["note"]
    with patch.object(cli, "fetch", return_value=listing.replace('</a>', '</a><a href="/product/other"></a>', 1)):
        doc = cli.lookup(["smoothie"])
        assert doc["meta"]["skipped_count"] == 1 and doc["meta"]["skipped"][0]["name"] == "Red & White"
        assert doc["results"][0]["slug"] == "blue-test"
    # Removing the cards from the published wrapper cannot establish an empty menu.
    empty = (listing[:listing.index('<div role="listitem"')]
             + '<div role="list" class="product-listing shop-listing w-dyn-items"></div>'
             + listing[listing.index("</body>"):])
    for bad in (empty, empty.replace("</div>", "Unavailable</div>"), listing.replace("listitem", "other")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.lookup(["smoothie"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=listing.replace("blue-test", "red-test")):
        assert cli.lookup(["smoothie"])["error"]["code"] == 6
    marker = '<div role="listitem"'
    red = marker + listing.split(marker)[1]
    # A missing role on the middle card must not merge it into the previous one.
    green = red.replace("red-test", "green-test").replace("Red", "Green").replace('role="listitem"', '')
    with patch.object(cli, "fetch", return_value=listing.replace(red, red + green)):
        result = cli.lookup(["smoothie"])
        assert result["meta"]["section_total"] == 3 and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"][0]["slug"] == "green-test"
        assert [row["slug"] for row in result["results"]] == ["red-test", "blue-test"]
    with patch.object(cli, "fetch", return_value=listing.replace("</body>", red + "</body>")):
        result = cli.lookup(["smoothie"])
        assert [row["slug"] for row in result["results"]] == ["blue-test"]
        assert result["meta"]["skipped_count"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (listing.encode(), "text/html", cli.BASE + "/menu/")
        assert cli.lookup(["smoothie"])["results"]
        fetch.return_value = (listing.encode(), "text/html", cli.BASE + "/category/juice")
        assert cli.lookup(["smoothie"])["error"]["code"] == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("menu, prices and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
