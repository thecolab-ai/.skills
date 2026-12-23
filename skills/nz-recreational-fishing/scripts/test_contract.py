#!/usr/bin/env python3
"""Offline MPI rule table and CLI checks."""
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
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PAGE = SAMPLE["auckland"]
AREA = "auckland-kermadec"
DAILY = "Maximum daily limit per active fisher"


class Checks(unittest.TestCase):
    def ask(self, *args, reply=PAGE, code=0):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), patch.object(cli, "datetime") as clock, \
                contextlib.redirect_stdout(out):
            clock.now.return_value = datetime(2026, 12, 23)
            self.assertEqual(cli.main([*args, "--json"]), code, out.getvalue()[:160])
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual(data["error"]["code"], code)
            self.assertEqual(data["results"], [])
        return data

    def test_snapper(self):
        data = self.ask(AREA, "--species", "snapper")
        self.assertEqual([(r["cells"][DAILY], r["cells"]["Min fish length (cm)"]) for r in data["results"]],
                         [("7", "30"), ("10", "27"), ("15", "27")])
        meta = data["meta"]
        self.assertEqual((meta["latest_data"], meta["species_rows"], meta["total"]), ("2026-12-22", 35, 3))
        self.assertIn("Cape Runaway", meta["table_notes"][0])
        self.assertIn("combined daily bag limit of 20", meta["context"])
        self.assertIn("Closed areas and special restrictions", meta["related_page_headings"])

    def test_shared_limits(self):
        rows = self.ask(AREA, "--species", "kingfish")["results"]
        self.assertEqual(rows[1]["cells"][DAILY], "Daily limit of 5 with no more than 3 kingfish")
        self.assertEqual(len(rows[1]["shared_limit_rows"]), 2)
        bait = self.ask(AREA, "--species", "anchovy")["results"][0]
        self.assertEqual(len(bait["shared_limit_rows"]), 7)
        self.assertIn("50", bait["cells"][DAILY])

    def test_kaikoura_and_challenger(self):
        rows, _ = cli.table_rows(SAMPLE["kaikoura"], 34)
        cod = [r["cells"] for r in rows if r["cells"]["Finfish species"] == "Blue cod"]
        self.assertEqual([r[DAILY] for r in cod], ["6", "2", "10"])
        self.assertIn("Taiāpure", cod[1]["Subarea"])
        self.assertEqual(len(rows[1]["shared_limit_rows"]), 5)
        rows, _ = cli.table_rows(SAMPLE["challenger"], 19)
        self.assertTrue(any(r["cells"][DAILY] == "5\n15" and "Vessel limit" in r["cells"]["Finfish species"] for r in rows))
        self.assertTrue(any(r["cells"]["Min fish length (cm)"] is None for r in rows))

    def test_changed_pages(self):
        for old, new in (("2026-12-22", "2024-12-22"), ("2026-12-22", "2027-01-01"), ("(cm)", "(mm)"),
                         ('rowspan="7"', 'rowspan="6"'), ("</tr>", ""), ("combined daily bag limit", "updated"),
                         ("Shellfish", "Crayfish"), ("Auckland and Kermadec", "Central")):
            self.assertIn(old, PAGE)
            self.ask(AREA, reply=PAGE.replace(old, new), code=6)
        for page in ("", PAGE[:800], PAGE + PAGE):
            self.ask(AREA, reply=page, code=6)

    def test_errors(self):
        self.ask(AREA, "--species", "nonexistent", code=2)
        self.ask("unknown", code=2)
        self.ask(AREA, reply=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(AREA, reply=cli.nzfetch.FetchError("down"), code=5)
        error = self.ask(AREA, reply=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
        self.assertEqual(error["error"]["retry_after"], "90")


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
        report["errors"].append("MPI table tests failed")
    report["checks"].append("finfish table fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
