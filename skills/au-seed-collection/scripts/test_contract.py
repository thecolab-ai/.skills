#!/usr/bin/env python3
"""Offline seed catalogue checks."""
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def packet_checks():
    related = ('<label class="_itmspec_listitm btn"><input data-variation="A4-03" checked>'
               '<span class="val">Packet 50 seeds</span><span data-price="2">$2.00</span></label>')
    quantity = (Path(__file__).resolve().parents[1] / "tests/fixtures/quantity.html").read_text()
    prefix, _, rest = PAGE.partition('<script type="application/ld+json">')
    raw, _, body = rest.partition("</script>")
    product = json.loads(raw)
    product["sku"] = "D3-01"
    product["offers"] = product["offers"][1]
    del product["offers"]["sku"]
    body = body.replace("A3-08_P", "D3-01").removesuffix("\n").removesuffix("</html>")
    before, _, after = body.partition("<label ")
    after = after.rpartition("</label>")[2]
    single = prefix + '<script type="application/ld+json">' + json.dumps(product) + "</script>" + before
    plain = '<span class="info">Standard seed packet, 225 seeds</span><div class="productprice regular">$1.50</div>'
    with patch.object(cli, "fetch", return_value=PAGE) as fetch:
        code, doc = run(ITEM.upper())
        assert not code and doc["meta"]["source_url"] == cli.ROOT + ITEM
        fetch.return_value = PAGE.replace("Best Months to Sow", "Best Months to Plant")
        code, planted = run(ITEM)
        assert not code and planted["results"] == doc["results"]
        assert planted["meta"]["sowing_months"] == doc["meta"]["sowing_months"]
        fetch.return_value = PAGE.replace(ITEM, ITEM.upper(), 2)
        assert run(ITEM)[0] == 0
        for slug in ("Borage", "tomato-laura's-bounty", "poppy-california-mission-bells-"):
            fetch.return_value = PAGE.replace(ITEM, slug)
            assert run(slug)[0] == 0, slug
        padded_name = PAGE.replace('"name": "Lettuce- Parris Island Cos"', '"name": "Lettuce-  Parris Island Cos "')
        fetch.return_value = padded_name
        assert run(ITEM)[0] == 0
        for panel in (plain, quantity):
            fetch.return_value = single + panel + after + related + "</html>"
            code, doc = run(ITEM)
            assert not code and doc["meta"]["total_packets"] == 1
            row, = doc["results"]
            assert row["sku"] == "D3-01" and "225 seeds" in row["packet"] and row["price_aud"] == "1.50"
        for key in ('data-minqty="1"', 'data-sku="D3-01"', '$1.50</span>'):
            fetch.return_value = single + quantity.replace(key, "changed", 1) + after + related + "</html>"
            assert run(ITEM)[0] == 6


def partial_packet(missing):
    code, doc = run(ITEM)
    m = doc["meta"]
    assert code == 0 and m["partial"] and m["skipped"] == [missing]
    assert m["total_packets"] == 2 and m["returned"] == m["skipped_count"] == 1
    row, = doc["results"]
    assert {row["sku"], missing} == {"A3-08", "Z5766_25g"}
    assert row["displayed_stock"] == ("In Stock" if row["sku"] == "A3-08" else None)


def extra_facts():
    slug = "tomato-laura's-bounty"
    page = PAGE.replace(ITEM, slug)
    with patch.object(cli, "fetch", return_value=page) as fetch:
        assert run("tomāto–laura’s-bounty")[0] == 0
        fetch.assert_called_once_with(cli.ROOT + slug)
        facts = {"Row Spacing": "50cm", "Plant Spacing": "20cm", "Plant Height": "90cm",
                 "Days Until Maturity": "60-80 days (baby leaves in 30 days)"}
        extra = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in facts.items())
        page = PAGE.replace("<small>Product code:", "<small>Seeds per gram: 820</small><small>Product code:")
        fetch.return_value = page.replace("<table><tr>", "<table>" + extra + "<tr>")
        guide = run(ITEM)[1]["meta"]["guide"]
        assert guide["Seeds per gram"] == "820" and facts.items() <= guide.items()
        fetch.return_value = PAGE.replace("<table><tr>", "<table>" + extra + extra + "<tr>")
        guide = run(ITEM)[1]["meta"]["guide"]
        assert set(guide) == {"Sowing Depth", "Germination"}
        broken = "<tr><th>Plant Height</th><td>90cm</tr>"
        fetch.return_value = PAGE.replace("<table><tr>", "<table>" + broken + "<tr>")
        assert "Plant Height" not in run(ITEM)[1]["meta"]["guide"]


def variation_checks():
    name = "Lettuce- Parris Island Cos"
    bulk = name + " 25g"
    page = PAGE.replace('"sku": "Z5766_25g"', f'"name": "{bulk}", "sku": "Z5766_25g"')
    page = page.replace(name + "</h1>", bulk + "</h1>")
    page = page.replace(" checked>", ">").replace('data-variation="Z5766_25g">', 'data-variation="Z5766_25g" checked>')
    with patch.object(cli, "fetch", return_value=page) as fetch:
        code, doc = run(ITEM)
        assert not code and doc["meta"]["name"] == bulk
        assert doc["results"][1]["displayed_stock"] == "In Stock"
        fetch.return_value = page.replace(bulk + "</h1>", name + " 1kg</h1>")
        assert run(ITEM)[0] == 6
        fetch.return_value = page.replace(bulk, "Other product")
        assert run(ITEM)[0] == 6
        marked = PAGE.replace('<span data-price="13.25">', '<span class="var-status">Out of stock</span><span data-price="13.25">')
        fetch.return_value = marked
        partial_packet("Z5766_25g")
        fetch.return_value = marked.replace("InStock", "OutOfStock", 1)
        code, doc = run(ITEM)
        assert not code and doc["results"][1]["displayed_stock"] == "Out of stock"
        fetch.return_value = PAGE[:PAGE.index("<h5>")] + PAGE[PAGE.index("<table><tr><th>"):]
        code, doc = run(ITEM)
        assert code == 6 and "chart" in doc["error"]["message"]


def hostile_checks():
    missing = (Path(__file__).resolve().parents[1] / "tests/fixtures/missing.html").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = ((PAGE + '<link rel="nofollow next" href="/part2">').encode(), "text/html", cli.ROOT + ITEM)
        assert run(ITEM)[0] == 6
        fetch.return_value = (PAGE.replace("</html>", '<a href="?page=2">Next</a></html>').encode(),
                              "text/html", cli.ROOT + ITEM)
        assert run(ITEM)[0] == 6
        fetch.return_value = (PAGE.encode(), "text/html", cli.ROOT + ITEM)
        assert run(ITEM.upper())[0] == 0
        fetch.return_value = (PAGE.encode(), "text/html", cli.ROOT)
        assert run(ITEM)[0] == 6
        fetch.return_value = (missing, "text/html", cli.ROOT + ITEM)
        assert run(ITEM)[0] == 6
    with patch.object(cli, "fetch", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another-product")[0] == 6
        for key in ("</html>", "checked", "title=\"May\"", "Sowing Depth",
                    "Best Months to Sow", "fa-check", "Germination", "A3-08_P", "Arid", "</td>"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        for key in ("2099", "InStock", "AUD"):
            fetch.return_value = PAGE.replace(key, "2001" if key == "2099" else "changed", 1)
            partial_packet("Z5766_25g")
            fetch.return_value = PAGE.replace(key, "2001" if key == "2099" else "changed")
            assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("$1.50", "$1.75")
        partial_packet("A3-08")
        fetch.return_value = PAGE.replace("25g</span>", "25g")
        partial_packet("Z5766_25g")
        fetch.return_value = PAGE.replace("BULK seed 25g", "BULK seed <span>25g</span>")
        assert run(ITEM)[1]["results"][1]["packet"] == "BULK seed 25g"
        fetch.return_value = PAGE.replace("data-variation", "changed", 1)
        code, doc = run(ITEM)
        assert not code and doc["meta"]["skipped"] == ["packet 1"] and doc["meta"]["total_packets"] == 2
        assert doc["meta"]["unmatched_offers"] == ["A3-08"]
        assert [r["sku"] for r in doc["results"]] == ["Z5766_25g"]
        fetch.return_value = PAGE.replace("data-variation", "changed")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace('"sku": "Z5766_25g"', '"sku": null')
        partial_packet("Z5766_25g")
        assert run(ITEM)[1]["meta"]["unmatched_offers"] == ["offer 1"]
        for label in ("Out of Stock", "Sold Out"):
            sold = PAGE.replace(">In Stock</span>", f">{label}</span>")
            fetch.return_value = sold
            partial_packet("A3-08")
            fetch.return_value = sold.replace("InStock", "OutOfStock")
            code, doc = run(ITEM)
            assert not code and doc["results"][0]["displayed_stock"] == label
            assert doc["results"][0]["availability"] == "OutOfStock"
            assert doc["results"][1]["displayed_stock"] is None
            fetch.return_value = sold.replace("schema.org/InStock\" class", "schema.org/OutOfStock\" class")
            partial_packet("A3-08")
        fetch.return_value = PAGE.replace("InStock", "OutOfStock", 2)
        partial_packet("A3-08")
        fetch.return_value = PAGE.replace("InStock", "OutOfStock", 1)
        code, doc = run(cli.ROOT + ITEM)
        assert code == 0 and doc["results"][1]["availability"] == "OutOfStock"
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 6
        for hidden in (b"<!--" + missing + b"--></html>", b"<script>" + missing + b"</script></html>",
                       missing + b'<h1>Maintenance</h1></html>'):
            fetch.side_effect.__cause__ = cli.HTTPError(cli.ROOT + ITEM, 404, "Missing", {}, io.BytesIO(hidden))
            assert run(ITEM)[0] == 6
        for target, body, expected in ((cli.ROOT, missing, 6), (cli.ROOT + ITEM, b"", 6),
                                       (cli.ROOT + ITEM, b"Unavailable", 6), (cli.ROOT + ITEM, missing, 2)):
            fetch.side_effect.__cause__ = cli.HTTPError(target, 404, "Missing", {}, io.BytesIO(body))
            assert run(ITEM)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        extra_facts()
        packet_checks()
        hostile_checks()
        variation_checks()
        result["checks"].extend(["climate chart", "expired or conflicting offers", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
