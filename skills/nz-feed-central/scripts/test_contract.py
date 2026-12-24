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
    def ask(self, *args, replies=None, html=SAMPLE["count_html"], code=0):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=replies or [{"products": PRODUCTS}]) as get, \
                patch.object(cli.nzfetch, "fetch_text", return_value=html):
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
        self.assertEqual(data["meta"]["total"], 51)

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


if __name__ == "__main__":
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
