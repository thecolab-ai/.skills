#!/usr/bin/env python3
"""Check licence fees and season without network access."""
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PAGE, SEASON = ["<html>" + "\n".join(SAMPLE[key]) + "</html>" for key in ("fees", "announcement")]


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, intro=SEASON, code=0):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[page, intro]):
            clock.now.return_value = datetime(2026, 12, 24)
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_table(self):
        data = self.ask("--category", "child")
        self.assertIsNone(data["meta"]["fee_date"])
        self.assertEqual(data["meta"]["advertised_season"], "2026/27")
        self.assertEqual(data["meta"]["total"], 9)
        self.assertEqual([r["fee_nzd"] for r in data["results"]], ["5.00", "13.50"])
        self.assertIn("grandchildren", data["meta"]["definitions"]["Family"])
        self.assertIn("except at", data["meta"]["definitions"]["Family licence"])
        self.assertEqual(self.ask("--period", "week")["results"][1]["fee_nzd"], "89.00")
        self.assertEqual(cli.season(SEASON, datetime(2027, 6, 30)), "2026/27")
        with self.assertRaises(ValueError):
            cli.season(SEASON, datetime(2027, 7, 1))

    def test_changes(self):
        for old, new in [("GST-inclusive", "GST-exclusive"), ("Week licence", "Day"),
                         ("$49.00", ""), ("$5.00", "0"), ("Adult", "Child"), ("</tr>", ""),
                         ("<html>", '<a rel="next">'), ("</html>", ""), ("Partner", "Citizen")]:
            self.ask(page=PAGE.replace(old, new, 1), code=6)
        self.ask(page="", code=6)
        self.ask(intro=SEASON.replace("2026/27", "2025/26"), code=6)
        self.ask(intro="", code=6)

    def test_errors(self):
        self.ask("--category", "senior", "--period", "24-hour", code=2)
        for arg in ("zzz", " "):
            self.ask("--category", arg, code=2)
        self.ask(page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(intro=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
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
        report["errors"].append("fee tests failed")
    report["checks"].append("fee fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
