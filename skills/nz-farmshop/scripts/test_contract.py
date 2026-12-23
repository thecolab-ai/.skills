#!/usr/bin/env python3
"""Check the CLI with trimmed FarmShop feeds and no live requests."""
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
        with patch.object(cli.nzfetch, "fetch_json", side_effect=replies or [INDEX, {"products": PRODUCTS}]) as get, \
                patch.object(cli.nzfetch, "fetch_text", return_value=html), \
                patch.object(cli, "datetime", wraps=datetime) as clock, contextlib.redirect_stdout(out):
            clock.now.return_value = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
            self.assertEqual(cli.main([*args, "--json"]), code, out.getvalue()[:170])
        self.urls = [call.args[0] for call in get.call_args_list]
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual(data["error"]["code"], code)
            self.assertEqual(data["results"], [])
        return data

    def test_variants(self):
        data = self.ask("products", "fencing-wire", "--query", "clamp")
        meta = data["meta"]
        self.assertEqual((meta["collection_products"], meta["before_filter"], meta["total"]), (6, 9, 2))
        a, b = data["results"]
        self.assertEqual((a["variant"], a["price_nzd"], a["available_online"]), ("10 pack", "27.50", False))
        self.assertEqual((b["variant"], b["price_nzd"], b["available_online"]), ("25 pack", "49.00", True))
        self.assertIsNone(b["sku"])
        self.assertTrue(a["url"].endswith("?variant=33007062155373"))
        self.assertEqual(self.ask("products", "fencing-wire", "--query", "14-WC100")["results"][0]["price_nzd"], "51.50")
        self.assertEqual(self.ask("collections", "--query", "jolt")["results"][0]["handle"], "jolt")

    def test_zero(self):
        rows = copy.deepcopy(PRODUCTS)
        rows[0]["variants"][0]["price"] = "0.00"
        data = self.ask("products", "fencing-wire", replies=[INDEX, {"products": rows}])
        self.assertEqual(data["meta"]["unknown_prices"], 1)
        self.assertIsNone(data["results"][0]["price_nzd"])

    def test_short_and_changed(self):
        for key, value in (("price", "27"), ("updated_at", "2010-02-01T04:00:00Z"), ("available", "false")):
            rows = copy.deepcopy(PRODUCTS)
            rows[0]["variants"][0][key] = value
            self.ask("products", "fencing-wire", replies=[INDEX, {"products": rows}], code=6)
        for rows in ([], PRODUCTS[:-1], PRODUCTS[:5] + PRODUCTS[:1]):
            self.ask("products", "fencing-wire", replies=[INDEX, {"products": rows}], code=6)
        self.ask("products", "fencing-wire", html="<html>missing</html>", code=6)
        self.ask("collections", replies=[{"collections": []}], code=6)

    def test_second_page(self):
        rows = []
        for i in range(51):
            row = copy.deepcopy(PRODUCTS[1])
            row["id"] = row["variants"][0]["product_id"] = i + 1
            row["variants"][0]["id"] = i + 100
            row["handle"] = f"item-{i}"
            rows.append(row)
        data = self.ask("products", "jolt", replies=[INDEX, {"products": rows[:50]}, {"products": rows[50:]}],
                        html=SAMPLE["count_html"].replace("6 Products", "51 Products"))
        self.assertTrue(self.urls[-1].endswith("page=2"))
        self.assertEqual(data["meta"]["total"], 51)

    def test_input_and_outages(self):
        self.ask("products", "unknown", code=2)
        self.ask("products", "fencing-wire", "--query", "missing", code=2)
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


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("catalogue tests failed")
    report["checks"].append("catalogue fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
