#!/usr/bin/env python3
"""Check the CLI with trimmed Kings Seeds feeds and no live requests."""
import contextlib
import copy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX = {"collections": SAMPLE["collections"]}
PRODUCTS = SAMPLE["products"]


class Checks(unittest.TestCase):
    def ask(self, *args, replies=None, html=SAMPLE["count_html"], code=0):
        out = io.StringIO()
        with patch.object(cli, "fetch_json", side_effect=replies or [INDEX, {"products": PRODUCTS}]) as get, \
                patch.object(cli, "fetch_text", return_value=html), \
                patch.object(cli, "datetime", wraps=datetime) as clock, contextlib.redirect_stdout(out):
            clock.now.return_value = datetime(2026, 12, 23, 13, tzinfo=timezone.utc)
            self.assertEqual(cli.main([*args, "--json"]), code, out.getvalue()[:170])
        self.urls = [call.args[0] for call in get.call_args_list]
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual(data["error"]["code"], code)
            self.assertEqual(data["results"], [])
        return data

    def test_packets(self):
        data = self.ask("products", "carrot", "--query", "NEBULA black")
        meta = data["meta"]
        self.assertEqual((meta["collection_products"], meta["before_filter"], meta["total"]), (14, 14, 1))
        row, = data["results"]
        self.assertEqual((row["variant"], row["price_nzd"], row["available_online"]), ("500 seeds", "6.00", False))
        self.assertEqual(row["sku"], "V8359.pkt")
        self.assertTrue(row["url"].endswith("?variant=45570799632692"))
        a, = self.ask("products", "carrot", "--query", "V8095")["results"]
        self.assertEqual((a["price_nzd"], a["available_online"]), ("4.00", True))
        self.assertEqual(self.ask("collections", "--query", "tomato")["results"][0]["handle"], "tomatoes")
        self.assertEqual(self.ask("collections")["meta"]["before_filter"], 4)
        self.assertEqual(self.ask("products", "‘Spring–Ōnion’")["meta"]["collection"], "spring-onion")
        self.assertIn("/spring-onion/products.json?", self.urls[-1])
        self.ask("products", "../carrot", code=2)
        self.assertFalse(self.urls)

    def test_other_variants(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"].insert(0, {"sku": "OTHER"})
        rows[1]["variants"] = [{"sku": "BULK"}]
        data = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
        self.assertEqual(data["meta"]["products_without_pkt"], 1)
        self.assertEqual(data["meta"]["total"], 13)
        self.assertEqual(data["results"][0]["sku"], "V8095.pkt")
        rows[0]["variants"].append({"sku": "ABC.pkt"})
        partial = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
        self.assertEqual(partial["meta"]["skipped_count"], 1)
        self.assertEqual(partial["meta"]["products_without_pkt"], 1)
        self.assertEqual(partial["meta"]["total"], 12)

    def test_collection_search_and_badges(self):
        index = copy.deepcopy(INDEX)
        index["collections"][2].update(handle="new-zealand-natives", title="New Zealand Natives")
        index["collections"].append({"title": "Bad Seeds"})
        found = self.ask("collections", "--query", "New–Zealand Natives", replies=[index])
        self.assertEqual(found["results"][0]["handle"], "new-zealand-natives")
        self.assertEqual(found["meta"]["skipped"], ["Collection Bad Seeds"])
        rows = copy.deepcopy(PRODUCTS)
        rows[0].update(title="Kowhai", tags=["badge::Bird’s-eye", "other::ignore", None])
        rows[1] = None
        found = self.ask("products", "new-zealand-natives", "--query", "kōwhai birds–eye",
                         replies=[index, {"products": rows}])
        self.assertEqual(found["meta"]["collection_updated_at"], "2026-12-21T12:07:06Z")
        self.assertEqual(found["results"][0]["badges"], ["Bird’s-eye"])
        self.assertEqual(found["meta"]["skipped"], ["Collection Bad Seeds", "Product page 1 row 2"])
        self.assertEqual(found["meta"]["skipped_count"], 2)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli.display(found)
        for value in ("Bird’s-eye", "Skipped 2", "Collection Bad Seeds", "2026-12-21T12:07:06Z"):
            self.assertIn(value, out.getvalue())
        self.ask("collections", "--query", "absent", replies=[index], code=6)
        self.ask("products", "unknown", replies=[index], code=6)

    def test_duplicate_packets(self):
        for key in ("sku", "id"):
            rows = copy.deepcopy(PRODUCTS)
            rows[1]["variants"][0][key] = rows[0]["variants"][0][key]
            result = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
            self.assertEqual(result["meta"]["total"], 12)
            self.assertEqual(result["meta"]["skipped_count"], 2)
            self.assertIn(rows[1]["title"], result["meta"]["skipped"][1])

    def test_ambiguous_packet_on_malformed_row(self):
        for field in ("sku", "id"):
            rows = copy.deepcopy(PRODUCTS)
            rows[1]["variants"][0][field] = rows[0]["variants"][0][field]
            rows[1]["variants"][0]["price"] = "invalid"
            result = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
            self.assertEqual(result["meta"]["skipped_count"], 2)
            self.assertEqual(result["meta"]["total"], 12)
            self.assertFalse(any(row["sku"] == "V8095.pkt" for row in result["results"]))

    def test_duplicate_identity_on_malformed_row(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[1]["id"] = rows[0]["id"]
        rows[1]["handle"] = None
        self.ask("products", "carrot", replies=[INDEX, {"products": rows}], code=6)
        index = copy.deepcopy(INDEX)
        index["collections"].append({"handle": "carrot"})
        self.ask("collections", replies=[index], code=6)

    def test_outage_notice(self):
        self.ask("products", "carrot", html=SAMPLE["count_html"] + "<p>Service unavailable</p>", code=6)

    def test_refresh_time(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"][0]["updated_at"] = "2010-02-01T04:00:00Z"
        data = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
        self.assertIsNone(data["meta"]["latest_data"])
        self.assertIsNone(data["results"][0]["updated_at"])

    def test_zero(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"][0]["price"] = "0.00"
        data = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
        self.assertEqual(data["meta"]["unknown_prices"], 1)
        self.assertIsNone(data["results"][0]["price_nzd"])

    def test_short_and_changed(self):
        for key, value in (("price", "27"), ("sku", None), ("available", "false")):
            rows = copy.deepcopy(PRODUCTS)
            rows[0]["variants"][0][key] = value
            result = self.ask("products", "carrot", replies=[INDEX, {"products": rows}])
            self.assertEqual(result["meta"]["skipped"], ["Product Carrot Amsterdam Sprint"])
            self.assertTrue(result["meta"]["partial"])
            self.assertEqual(result["meta"]["products_without_pkt"], 0)
            self.assertEqual(len(result["results"]), 13)
            self.ask("products", "carrot", "--query", "Amsterdam", replies=[INDEX, {"products": rows}], code=6)
        self.ask("products", "carrot", replies=[INDEX, {"products": [None] * 14}], code=6)
        self.ask("products", "carrot", html=SAMPLE["count_html"] + "Under maintenance", code=6)
        for rows in ([], PRODUCTS[:-1], PRODUCTS[:-1] + PRODUCTS[:1]):
            self.ask("products", "carrot", replies=[INDEX, {"products": rows}], code=6)
        self.ask("products", "carrot", html="<html>missing</html>", code=6)
        self.ask("collections", replies=[{"collections": [], "next": "more"}], code=6)
        self.ask("collections", replies=[{"collections": [], "errors": ["maintenance"]}], code=6)
        self.ask("collections", replies=[{"collections": [INDEX["collections"][2]]}], code=6)
        self.ask("products", "carrot", replies=[INDEX, {"products": [], "errors": ["timeout"]}],
                 html=SAMPLE["count_html"].replace("14 Products", "0 Products") + "</html>", code=6)

    def test_duplicate_feed_keys(self):
        body = '{"collections":[{"handle":"carrot"}],"collections":[]}'
        with patch.object(cli, "fetch_text", return_value=body):
            with self.assertRaises(ValueError):
                cli.page(cli.SITE + "/collections.json", "collections", 250, 1)

    def test_redirects(self):
        url = cli.SITE + "/collections/carrot/products.json"
        body = (ROOT / "tests/fixtures/empty-products.json").read_bytes()
        for final in (url, url + "?limit=50&page=1", url.replace("carrot", "beans") + "?limit=50&page=2"):
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
                with self.assertRaises(ValueError):
                    cli.page(url, "products", 50, 2)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url + "?page=2&limit=50")):
            self.assertEqual(cli.page(url, "products", 50, 2), [])
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"", "text/html", cli.SITE + "/collections/beans")):
            with self.assertRaises(ValueError):
                cli.fetch_text(cli.SITE + "/collections/carrot")

    def test_second_page(self):
        rows = []
        for i in range(51):
            row = copy.deepcopy(PRODUCTS[1])
            row["id"] = row["variants"][0]["product_id"] = i + 1
            row["variants"][0]["id"] = i + 100
            row["handle"] = f"item-{i}"
            row["variants"][0]["sku"] = f"X{i}.pkt"
            rows.append(row)
        data = self.ask("products", "tomatoes", replies=[INDEX, {"products": rows[:50]}, {"products": rows[50:]}],
                        html=SAMPLE["count_html"].replace("14 Products", "51 Products"))
        self.assertTrue(self.urls[-1].endswith("page=2"))
        self.assertEqual(data["meta"]["total"], 51)
        rows[0] = {}
        data = self.ask("products", "tomatoes", replies=[INDEX, {"products": rows[:50]}, {"products": rows[50:]}],
                        html=SAMPLE["count_html"].replace("14 Products", "51 Products"))
        self.assertEqual(data["meta"]["total"], 50)
        self.assertEqual(data["results"][-1]["sku"], "X50.pkt")
        self.ask("products", "tomatoes", replies=[INDEX, {"products": rows[:50]}, {"products": []}],
                 html=SAMPLE["count_html"].replace("14 Products", "51 Products"), code=6)

    def test_input_and_outages(self):
        self.ask("products", "unknown", code=2)
        self.ask("products", "carrot", "--query", "missing", code=2)
        self.ask("collections", replies=[cli.nzfetch.Blocked("wall")], code=4)
        self.ask("collections", replies=[cli.nzfetch.FetchError("down")], code=5)
        err = self.ask("collections", replies=[cli.nzfetch.RateLimited("429", retry_after="30")], code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty():
    from contextlib import redirect_stdout

    index = json.loads((ROOT / "tests/fixtures/empty-collections.json").read_text())
    products = json.loads((ROOT / "tests/fixtures/empty-products.json").read_text())
    with patch.object(cli, "fetch_json", return_value=index), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["collections", "--json"]) == 0
        assert json.loads(out.getvalue())["results"] == []
    # Exercise count agreement separately. The live empty products page is a terminal JSON page.
    empty = "<html>" + SAMPLE["count_html"].replace("14 Products", "0 Products") + "</html>"
    replies = [INDEX, products]
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_text", return_value=empty), patch.object(
                cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["products", "carrot", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("catalogue tests failed")
    report["checks"].append("catalogue fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
