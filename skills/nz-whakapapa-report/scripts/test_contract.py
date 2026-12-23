#!/usr/bin/env python3
"""Offline checks for summer reports, summary notices and local dates."""
from datetime import datetime, timezone
import json
from pathlib import Path
import io
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
REPORT = "".join(SAMPLE["report"])
PRINT = "".join(SAMPLE["print"])
NOW = datetime(2026, 12, 23, 11, 0, tzinfo=timezone.utc)


class Checks(unittest.TestCase):
    def ask(self, page=REPORT, report=PRINT, code=0, now=NOW, args=()):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[page, report]):
            clock.now.return_value = now
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_summer(self):
        data = self.ask()
        self.assertEqual(data["meta"]["latest_data"], "2026-12-23T06:45:00+13:00")
        self.assertEqual(data["meta"]["total"], 8)
        self.assertIn("Christmas Day", data["meta"]["summary"])
        road, sky = data["results"][:2]
        self.assertIsNone(road["wheel_requirements"])
        self.assertIn("3:30pm", sky["details"])
        self.assertEqual(data["results"][-1]["label"], "Yes")

    def test_dates(self):
        self.ask(now=datetime(2026, 12, 24, 0, tzinfo=timezone.utc), code=6)
        self.ask(now=datetime(2026, 12, 22, 16, tzinfo=timezone.utc), code=6)
        data = self.ask(REPORT.replace("Wed 23rd", "Thu 31st"), PRINT.replace("Wed 23rd", "Thu 31st"),
                        now=datetime(2026, 12, 31, 12, tzinfo=timezone.utc))
        self.assertEqual(data["meta"]["latest_data"], "2026-12-31T06:45:00+13:00")

    def test_incomplete(self):
        for old, new in [("Wild West Trail", "Meads Wall Trail"), ("subInfo_b", "changed"),
                         ("Yes", " "), ("</html>", ""), ("Bruce Road", "Road"),
                         ("<html>", '<a rel="next">'), ("item_b", "item")]:
            self.ask(REPORT.replace(old, new), code=6)
        for old, new in [("OPEN", "CLOSED"), ("6:45", "6:46"), ("SUMMARY", "Other"), ("</html>", "")]:
            self.ask(report=PRINT.replace(old, new), code=6)
        self.ask("", code=6)

    def test_errors(self):
        self.ask(args=["--unknown"], code=2)
        self.ask(cli.nzfetch.Blocked("wall"), code=4)
        self.ask(report=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(report=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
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
        report["errors"].append("summer report tests failed")
    report["checks"].append("summer report fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
