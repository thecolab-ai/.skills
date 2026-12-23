#!/usr/bin/env python3
"""Offline checks for the national wool sale workbook."""
import contextlib
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DETAILS, PRICES, HISTORY = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
SAMPLE_COUNTS = {"Merino": 1, "Crossbred Fleece": 1, "XBD Lambs": 2}


class Checks(unittest.TestCase):
    def ask(self, *args, details=DETAILS, prices=PRICES, history=HISTORY, code=0, now=datetime(2026, 12, 23)):
        out = io.StringIO()
        pages = [details, history] if "season" in args else [details, prices, history]
        with patch.object(cli, "SECTIONS", SAMPLE_COUNTS), patch.object(cli, "datetime") as clock, \
                patch.object(cli.nzfetch, "fetch_text", side_effect=pages), contextlib.redirect_stdout(out):
            clock.now.return_value = now
            self.assertEqual(cli.main([*args, "--json"]), code, out.getvalue()[:120])
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual(data["error"]["code"], code)
            self.assertEqual(data["results"], [])
        return data

    def test_match(self):
        data = self.ask("prices", "--query", "good 100-150mm")
        row, = data["results"]
        self.assertEqual((row["price_c_per_kg"], row["previous_c_per_kg"]), (615, 640))
        self.assertEqual(data["meta"]["before_filter"], 4)
        self.assertIn("no separate date", data["meta"]["note"])
        self.assertIsNone(self.ask("prices", "--query", "merino")["results"][0]["price_c_per_kg"])
        self.assertIsNone(self.ask("prices", "--query", "30.5")["results"][0]["previous_c_per_kg"])

    def test_season(self):
        data = self.ask("season")
        self.assertEqual([r["swi_c_per_kg"] for r in data["results"]], [605, 598])
        self.assertEqual(data["meta"]["latest_data"], "2026-12-17")
        self.assertEqual(data["meta"]["previous"]["sale"], "C23")

    def test_bad_sheet(self):
        for a, b in [("Price (c/kg)", "Price"), ("</html>", ""), ("1R3", "1R4"),
                     ("615", "650"), ("NA", "#REF!"), ("<table>", '<a rel="next"><table>'),
                     ("XBD Lambs", "New grade")]:
            self.ask("prices", prices=PRICES.replace(a, b), code=6)
        self.ask("prices", prices="", code=6)
        for value in ["598", "2026-12-03", "C25"]:
            self.ask("prices", history=HISTORY.replace(value, "600"), code=6)
        self.ask("prices", now=datetime(2027, 2, 1), code=6)
        self.ask("season", now=datetime(2026, 12, 16), code=6)

    def test_errors(self):
        for term in ("  ", "ZZZ"):
            self.ask("prices", "--query", term, code=2)
        self.ask("season", "--query", "merino", code=2)
        self.ask("prices", details=cli.nzfetch.Blocked("wall"), code=4)
        self.ask("prices", history=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask("prices", prices=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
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
        report["errors"].append("wool sale tests failed")
    report["checks"].append("wool sale fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
