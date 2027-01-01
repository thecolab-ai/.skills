#!/usr/bin/env python3
"""Check the CLI with trimmed Feed Central feeds and no live requests."""
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PRODUCTS = SAMPLE["products"]


class Checks(unittest.TestCase):
    def test_vendor_sku_and_store_warning(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["vendor"] = "Ōta's Mill"
        rows[0]["variants"][0]["sku"] = "ABC-1"
        data = self.ask("hay-chaff", "--query", "Ota’s Mill ABC–1", replies=[{"products": rows}])
        item, = data["results"]
        self.assertEqual((item["vendor"], item["sku"]), ("Ōta's Mill", "ABC-1"))
        self.assertIsNone(item["availability_warning"])
        pickup = self.ask("hay-chaff")["results"][-1]
        self.assertTrue(pickup["available_online"])
        self.assertIn("IN-STORE ONLY", pickup["availability_warning"])
        with patch.object(cli, "read", return_value=self.ask("hay-chaff")), patch("sys.stdout", new_callable=io.StringIO) as out:
            cli.main(["hay-chaff"])
            self.assertIn("IN-STORE ONLY", out.getvalue())

    def test_restriction_typography(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["body_html"] = "<p>“Pick–up only”</p>"
        rows[0]["tags"] = ["PRE‑ORDER ONLY"]
        row = self.ask("hay-chaff", replies=[{"products": rows}])["results"][0]
        self.assertEqual(row["description_restrictions"], ["“Pick–up only”"])
        self.assertEqual(row["preorder_tag"], "PRE‑ORDER ONLY")
        self.ask("hay-chaff", "--query", "&#8217;", code=2)

    def test_isolate_damaged_product(self):
        for bad in (None, {}, dict(PRODUCTS[0], id=[]), dict(PRODUCTS[0], variants=[]),
                    dict(PRODUCTS[0], variants=None), dict(PRODUCTS[0], tags=False)):
            reply = {"products": [bad, PRODUCTS[1]]}
            data = self.ask("hay-chaff", replies=[reply])
            self.assertEqual(data["meta"]["skipped_count"], 1)
            self.assertEqual(data["results"][0]["title"], PRODUCTS[1]["title"])
            self.assertIn("Sample Hay Bag" if bad else "(untitled)", data["meta"]["skipped"][0])
            miss = self.ask("hay-chaff", "--query", "bag", replies=[reply], code=6)
            self.assertEqual(miss["meta"]["skipped"], data["meta"]["skipped"])

    def test_conflicting_variant(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"][1]["id"] = 11
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        self.assertEqual(data["meta"]["returned"], 1)
        self.assertEqual(data["meta"]["skipped_count"], 2)
        for label in ("Small", "Large"):
            self.assertIn(f"Sample Hay Bag ({label})", " ".join(data["meta"]["skipped"]))
        self.ask("hay-chaff", "--query", "Small", replies=[{"products": rows}], code=6)
        rows[0]["variants"][1] = rows[0]["variants"][0].copy()
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        self.assertEqual(data["meta"]["returned"], 2)
        self.assertEqual(data["meta"]["skipped_count"], 1)

    def test_invalid_handles_do_not_identify_products(self):
        rows = [dict(p, handle=" ") for p in PRODUCTS] + [dict(PRODUCTS[1], id=3)]
        rows[2]["variants"] = [dict(rows[2]["variants"][0], product_id=3)]
        data = self.ask("hay-chaff", replies=[{"products": rows}],
                        html=SAMPLE["count_html"].replace("2 products", "3 products"))
        self.assertEqual((data["meta"]["returned"], data["meta"]["skipped_count"]), (1, 2))

    def ask(self, *args, replies=None, html=SAMPLE["count_html"], code=0):
        with patch.object(cli, "fetch_json", side_effect=replies or [{"products": PRODUCTS}]) as get, \
                patch.object(cli, "fetch_text", return_value=html):
            data = cli.read([*args, "--json"])
        self.urls = [call.args[0] for call in get.call_args_list]
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code, data.get("error"))
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_variants(self):
        data = self.ask("hay-chaff", "--query", "bag")
        meta = data["meta"]
        self.assertEqual((meta["collection_products"], meta["total"], meta["returned"]), (2, 3, 2))
        self.assertTrue(meta["gst_included"])
        self.assertIsNone(meta["latest_data"])
        self.assertIsNone(data["results"][0]["updated_at"])
        self.ask("hay-chaff", "--query", "AB-X1", code=2)
        a, b = data["results"]
        self.assertEqual((a["variant"], a["price_nzd"], a["available_online"]), ("Small", "13.00", False))
        self.assertEqual((b["variant"], b["price_nzd"], b["available_online"]), ("Large", "20.00", True))
        self.assertIsNone(b["sku"])
        self.assertIsNone(a["pickup_tag"])
        self.assertEqual(self.ask("hay-chaff", "--query", "ABX1")["results"], [a])
        item, = self.ask("hay-chaff", "--query", "hay 12kg")["results"]
        self.assertEqual(item["pickup_tag"], "PICK UP ONLY")
        self.assertIsNone(item["variant"])
        self.assertIn("example-hay%E2%84%A2%C2%AE?variant=21", item["url"])

    def test_preorder(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["tags"].append("PRE ORDER ONLY")
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        large, pickup = data["results"][1:]
        self.assertTrue(large["available_online"])
        self.assertIsNone(large["pickup_tag"])
        self.assertEqual(large["preorder_tag"], "PRE ORDER ONLY")
        self.assertIsNone(pickup["preorder_tag"])
        with patch.object(cli, "read", return_value=data), patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(cli.main(["hay-chaff"]), 0)
            self.assertIn("Online flag True | PRE ORDER ONLY", out.getvalue())

    def test_description_pickup(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["body_html"] = "<p><span>Pick-up&nbsp;Only</span></p><p>Example</p>"
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        large = data["results"][1]
        self.assertTrue(large["available_online"])
        self.assertIsNone(large["pickup_tag"])
        self.assertEqual(large["description_restrictions"], ["Pick-up Only"])
        with patch.object(cli, "read", return_value=data), patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(cli.main(["hay-chaff"]), 0)
            self.assertIn("Online flag True | Description: Pick-up Only", out.getvalue())
            self.assertNotIn("delivery unknown", out.getvalue())
        rows[0]["body_html"] = "<p>Not pick-up only</p>"
        result = self.ask("hay-chaff", replies=[{"products": rows}])
        self.assertEqual(result["results"][0]["description_restrictions"], [])
        del rows[0]["body_html"]
        self.assertTrue(self.ask("hay-chaff", replies=[{"products": rows}])["meta"]["partial"])

    def test_zero(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"][0]["price"] = "0.00"
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        self.assertIsNone(data["results"][0]["price_nzd"])

        rows[0]["variants"][0]["price"] = "00.00"
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        self.assertIsNone(data["results"][0]["price_nzd"])

    def test_invalid_product_reference(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"][0]["product_id"] = True
        data = self.ask("hay-chaff", replies=[{"products": rows}])
        self.assertEqual(data["meta"]["skipped_count"], 1)

    def test_short_and_changed(self):
        for key, value in (("price", "27"), ("available", "false")):
            rows = copy.deepcopy(PRODUCTS)
            rows[0]["variants"][0][key] = value
            data = self.ask("hay-chaff", replies=[{"products": rows}])
            self.assertEqual(len(data["results"]), 2)
            self.assertEqual(data["meta"]["skipped_count"], 1)
            self.assertIn("product 1, variant 1", data["meta"]["skipped"][0])
        rows = copy.deepcopy(PRODUCTS)
        del rows[0]["variants"][0]["sku"]
        rows[0]["variants"][0]["updated_at"] = "2010-02-01T04:00:00Z"
        self.assertIsNone(self.ask("hay-chaff", replies=[{"products": rows}])["results"][0]["sku"])
        for rows in ([], PRODUCTS[:-1], PRODUCTS[:1] * 2):
            self.ask("hay-chaff", replies=[{"products": rows}], code=6)
        self.ask("hay-chaff", html=SAMPLE["count_html"][:-7], code=6)
        self.ask("livestock", code=6)

    def test_redirects(self):
        url = cli.SITE + "/collections/hay-chaff"
        html = (SAMPLE["count_html"].encode(), "text/html", url + "/")
        body = json.dumps({"products": PRODUCTS}).encode()
        with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
            for suffix in ("?page=1&limit=50", "?limit=50", "?limit=50&page=2"):
                fetch.side_effect = [html, (body, "application/json", url + "/products.json" + suffix)]
                data = cli.read(["hay-chaff"])
                if suffix.startswith("?page=1"):
                    self.assertEqual(data["meta"]["total"], 3)
                else:
                    self.assertEqual(data["error"]["code"], 6)
            fetch.side_effect = [(html[0], html[1], cli.SITE)]
            self.assertEqual(cli.read(["hay-chaff"])["error"]["code"], 6)

    def test_second_page(self):
        rows = []
        for i in range(51):
            row = copy.deepcopy(PRODUCTS[1])
            row["id"] = row["variants"][0]["product_id"] = i + 1
            row["variants"][0]["id"] = i + 100
            row["handle"] = f"item-{i}"
            rows.append(row)
        data = self.ask("hay-chaff", replies=[{"products": rows[:50]}, {"products": rows[50:]}],
                        html=SAMPLE["count_html"].replace("2 products", "51 products"))
        self.assertTrue(self.urls[-1].endswith("page=2"))
        self.ask("hay-chaff", replies=[{"products": rows[:50]}, {"products": []}],
                 html=SAMPLE["count_html"].replace("2 products", "51 products"), code=6)
        self.assertEqual(data["meta"]["total"], 51)
        # A damaged title or missing identifier must not mask a repeated page.
        for damage in ({"title": None}, {"handle": None}, {"id": None}):
            repeated = dict(rows[0], **damage)
            self.ask("hay-chaff", replies=[{"products": rows[:50]}, {"products": [repeated]}],
                     html=SAMPLE["count_html"].replace("2 products", "51 products"), code=6)
        rows[0] = None
        partial = self.ask("hay-chaff", replies=[{"products": rows[:50]}, {"products": rows[50:]}],
                           html=SAMPLE["count_html"].replace("2 products", "51 products"))
        self.assertEqual((partial["meta"]["total"], partial["meta"]["skipped_count"]), (50, 1))

    def test_input_and_outages(self):
        self.ask("unknown", code=2)
        self.ask("hay-chaff", "--query", "missing", code=2)
        self.ask("hay-chaff", replies=[cli.nzfetch.Blocked("wall")], code=4)
        self.ask("hay-chaff", replies=[cli.nzfetch.FetchError("down")], code=5)
        err = self.ask("hay-chaff", replies=[cli.nzfetch.RateLimited("429", retry_after="30")], code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


def check_empty_listing():
    from contextlib import redirect_stdout
    page = (ROOT / "tests/fixtures/empty.html").read_text().replace("/merch", "/hay-chaff")
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch_json", return_value=source), patch.object(cli, "fetch_text", return_value=page), redirect_stdout(output):
            code = cli.main(['hay-chaff'] + options)
        return code, output.getvalue()

    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No products listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No products listed" in text
    assert invoke({"products": PRODUCTS}, ["--json"])[0] == 6
    assert invoke(dict(empty, error="maintenance"), ["--json"])[0] == 6
    original = page
    for extra in ("<a href='/products/hay'>Hay</a>", "<a rel='nofollow next'>More</a>"):
        page = original.replace("</html>", extra + "</html>")
        assert invoke(empty, ["--json"])[0] == 6
    page = original.replace("No product found", "Unavailable")
    assert invoke(empty, ["--json"])[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("catalogue tests failed")
    report["checks"].append("catalogue fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
