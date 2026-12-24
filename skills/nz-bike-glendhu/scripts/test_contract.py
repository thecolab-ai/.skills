#!/usr/bin/env python3
"""Check trail directory and card consistency without network access."""
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = "".join(json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8")))


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, code=0):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
            clock.now.return_value = datetime(2026, 12, 24)
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_labels(self):
        data = self.ask("--name", "kakariki")
        self.assertEqual(data["meta"]["latest_data"], "2026-12-23")
        old = self.ask('--name', 'kakariki', page=PAGE.replace('23/12/2026', '21/06/2026'))
        self.assertIn('outdated', old['meta']['note'])
        self.assertEqual(old['results'], data['results'])
        self.assertIn("24th December", data["meta"]["trail_report_heading"])
        self.assertEqual(data["meta"]["total"], 2)
        row, = data["results"]
        self.assertEqual((row["length"], row["elevation"]), ("3.6km", "149m climb"))
        self.assertEqual(self.ask()["results"][1]["label"], "Closed")

    def test_holiday_report(self):
        page = PAGE.replace("<div><p><strong>", "<div><div>\n<p><strong>").replace(
            "</strong></p></div>", "</strong></p></div></div>").replace(
            'park-status__value">Open', 'park-status__value">Closed')
        data = self.ask("--name", "kakariki–climb", page=page)
        self.assertEqual(data["meta"]["park_report"]["Park status"], "Closed")
        self.assertEqual(data["results"][0]["label"], "Open")

    def test_measurements(self):
        page = PAGE.replace("149m climb", "").replace("692m", "692")
        data = self.ask(page=page)
        self.assertTrue(data["meta"]["partial"])
        self.assertIn(data["results"][0]["name"], data["meta"]["note"])
        self.assertIsNone(data["results"][0]["elevation"])
        self.assertIsNone(data["results"][1]["length"])
        self.assertEqual(self.ask("--name", "Volume", page=page)["results"][0]["label"], "Closed")

    def test_changes(self):
        for old, new in [('data-status="Closed"', 'data-status="Open"'), ('1/2', '2/2'),
                         ('data-slide-number="1"', 'data-slide-number="0"'),
                         ('23/12/2026', '25/12/2026'),
                         ('trail-ul__trail-li', 'new'), ('trial-slider__heading', 'other'),
                         ('<html>', '<a rel="next">'), ('</html>', ''),
                         ('</html>', '<a aria-label="Next page" href="?page=2">&gt;</a></html>')]:
            self.ask(page=PAGE.replace(old, new, 1), code=6)
        self.ask(page="", code=6)

    def test_errors(self):
        for arg in ("zzz", " "):
            self.ask("--name", arg, code=2)
        self.ask(page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(page=cli.nzfetch.FetchError("down"), code=5)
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
        report["errors"].append("trail tests failed")
    report["checks"].append("trail fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
