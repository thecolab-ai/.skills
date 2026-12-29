#!/usr/bin/env python3
"""Offline tests for catalogue integrity, changed units and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def cases():
    doc = check_fixture()
    empty = doc["products"].split("<url>")[0] + "</urlset>"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (doc["index"].encode(), "text/xml", cli.INDEX),
            (doc["products"].encode(), "text/xml", cli.ROOT + "/sitemap_products_1.xml")]):
        assert cli.request(["search", "roll"])["error"]["code"] == 6
    with patch.object(cli, "fetch") as fetch:
        for args in (["search", ""], ["nutrition", "../products/x"], ["nutrition", "a?b"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        for old, new in (("100g", "50g"), ("Sodium", "Salt"),
                         ("Serving size:", "Amount:"), ("example-roll", "example-loaf"), ("</html>", "")):
            fetch.return_value = doc["page"].replace(old, new)
            data = cli.request(ARGS)
            assert data["error"]["code"] == 6 and not data["results"]
        for index, products, term, code in (
            (doc["index"], doc["products"], "missing", 2),
            (doc["index"], empty, "roll", 6),
            (doc["index"], empty.replace("</urlset>", "Unavailable</urlset>"), "roll", 6),
            (doc["index"], doc["products"].replace("<url>", "<item>").replace("</url>", "</item>"), "roll", 6),
            (doc["index"], doc["products"][:-10], "roll", 6),
            (doc["index"].replace("www.bakersdelight", "other"), doc["products"], "roll", 6),
            (doc["index"].replace("</sitemapindex>", "<sitemap><loc>sitemap_products_2</loc></sitemap></sitemapindex>"),
             doc["products"], "roll", 6),
        ):
            fetch.side_effect = [index, products]
            assert cli.request(["search", term])["error"]["code"] == code
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
        assert cli.request(ARGS)["error"]["retry_after"] == "30"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


def partial_records():
    doc = check_fixture()
    products = doc["products"].replace("Example Roll", "Example &amp; Bacon Roll")
    bad = "<url><loc>" + cli.PRODUCT + "odd</loc><title>Odd roll</title></url>"
    products = products.replace("</urlset>", bad + "</urlset>")
    with patch.object(cli, "fetch", side_effect=[doc["index"], products] * 2):
        data = cli.request(["search", "Bāker’s Delight Example–and bacon"])
        assert data["results"][0]["slug"] == "example-roll"
        assert data["meta"]["total"] == 2 and data["meta"]["partial"]
        assert data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["name"] == "Odd roll"
        assert cli.request(["search", "odd"])["error"]["code"] == 6
    with patch.object(cli, "fetch") as fetch:
        for old, new in (("350mg", "350g"), ("175mg", "")):
            fetch.return_value = doc["page"].replace(old, new)
            data = cli.request(ARGS)
            row, = data["results"]
            assert len(row["nutrients"]) == 7 and row["omitted_nutrients"] == ["Sodium"]
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["skipped"][0]["name"] == "Sodium"
        extra = "".join(f"<tr><td>{name}</td><td>{serve}</td><td></td><td>{hundred}</td></tr>"
                        for name, serve, hundred in (("- Omega-3 ALA", "20mg", "40mg"),
                                                     ("Magnesium", "5mg (2% RDI*)", "10 mg"),
                                                     ("Iron", "mg", "4mg"), ("Unknown", "1g", "2g")))
        fetch.return_value = doc["page"].replace("</tbody>", extra + "</tbody>")
        data = cli.request(ARGS)
        row, = data["results"]
        assert [n["per_serve"] for n in row["additional_nutrients"]] == ["0g", "20mg", "5mg (2% RDI*)"]
        assert row["omitted_nutrients"] == ["Iron", "Unknown"] and data["meta"]["skipped_count"] == 2
        assert len(row["nutrients"]) == 8
        out = io.StringIO()
        with redirect_stdout(out):
            assert cli.main(ARGS[:2]) == 0
        assert "Skipped 2" in out.getvalue() and "Omega-3 ALA | 20mg | 40mg" in out.getvalue()


def conflicting_extras():
    doc = check_fixture()
    duplicate = "<tr><td>- Trans</td><td>1g</td><td></td><td>2g</td></tr>"
    with patch.object(cli, "fetch", return_value=doc["page"].replace("</tbody>", duplicate + "</tbody>")):
        data = cli.request(ARGS)
    row, = data["results"]
    assert row["additional_nutrients"] == [] and len(row["nutrients"]) == 8
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert [s["position"] for s in data["meta"]["skipped"]] == [5, 10]


def conflicting_listings():
    doc = check_fixture()
    other = doc["products"].split("<url>")[1].split("</urlset>")[0]
    extra = "<url>" + other.replace("Example Roll", "Different Roll")
    extra += "<url>" + other.replace("example-roll", "plain-roll").replace("Example Roll", "Plain Roll")
    products = doc["products"].replace("</urlset>", extra + "</urlset>")
    with patch.object(cli, "fetch", side_effect=[doc["index"], products] * 2):
        data = cli.request(["search", "roll"])
        assert [x["slug"] for x in data["results"]] == ["plain-roll"]
        assert data["meta"]["skipped_count"] == 2 and data["meta"]["total"] == 3
        assert cli.request(["search", "example"])["error"]["code"] == 6


if __name__ == "__main__":
    conflicting_extras()
    conflicting_listings()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    partial_records()
    result["checks"].append("sitemap_nutrients_units_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
