#!/usr/bin/env python3
"""Check Great Ride directory fields without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = "".join(json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8")))


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, code=0, final=cli.SOURCE_URL):
        reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
        with patch.object(cli, "EXPECTED", 2), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_rides(self):
        data = self.ask()
        self.assertIsNone(data["meta"]["updated_at"])
        self.assertIn("freshness unknown", data["meta"]["scope"])
        self.assertTrue(data["meta"]["paging_complete"])
        self.assertEqual(data["meta"]["total"], 2)
        first, second = data["results"]
        self.assertEqual(first["distance_km"], 231)
        self.assertEqual(first["riding_time"], "1–6 days")
        self.assertEqual(second["distance_km"], 73.5)
        self.assertEqual(second["headline_grade"], "Intermediate")
        self.assertEqual(second["grade_percent"]["Expert"], 10)
        self.assertEqual(self.ask("--region", "marlborough")["results"], [second])
        self.assertEqual(self.ask("--trail", "NGA ARA", "--region", "Ruapehu")["results"], [first])

    def test_directory_labels(self):
        extra = ('<div class="ride-summary__details-item--experience"><strong>rivers &amp; lakes</strong></div>'
                 '<div class="ride-summary__intro"><p>TRAIL ALERT: Click &gt; for details.</p></div>')
        page = PAGE.replace("Queen Charlotte", "Alps 2 Ocean").replace("Marlborough", "Nelson/Tasman")
        data = self.ask("--region", "Nelson / Tasman", "--trail", "Alps–to Ocean",
                        page=page.replace("</html>", extra + "</html>"))
        row, = data["results"]
        self.assertEqual(row["experience"], "rivers & lakes")
        self.assertEqual(row["alert_label"], "TRAIL ALERT")
        self.assertIsNone(self.ask()["results"][0]["alert_label"])
        with patch.object(cli, "read", return_value=data), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main([]), 0)
        self.assertIn("TRAIL ALERT", out.getvalue())
        self.assertIn("rivers & lakes", out.getvalue())

    def test_bad_card_cannot_claim_a_later_ride(self):
        page = PAGE.replace("/mountains-to-sea", "/queen-charlotte-track", 1)
        data = self.ask("--trail", "Queen Charlotte", page=page)
        self.assertEqual(data["meta"]["skipped"], 1)
        self.assertEqual(data["results"][0]["distance_km"], 73.5)

    def test_literal_trail_name(self):
        page = PAGE.replace("Queen Charlotte", "Alps to Ocean")
        self.assertEqual(self.ask("--trail", "Alps to Ocean", page=page)["meta"]["returned"], 1)

    def test_partial(self):
        for old, new in [('Expert: 10%', 'Expert: 9%'), ('Advanced:', 'Hard:'),
                         ('73.5km', '73.5mi'), ('1–6 days', '1–6 weeks'), ('Marlborough', ''),
                         ('>Intermediate</figcaption>', '>Other</figcaption>'),
                         ('Queen Charlotte', 'Unknown'), ('class="ride-summary__link"', '')]:
            with self.subTest(old=old):
                data = self.ask(page=PAGE.replace(old, new, 1))
                self.assertEqual(len(data["results"]), 1)
                self.assertEqual(data["meta"]["skipped"], 1)
                self.assertTrue(data["meta"]["partial"])
                bad = "Mountains to Sea" if "Queen" in data["results"][0]["ride"] else "Queen Charlotte"
                self.assertIn(bad, data["meta"]["warning"])
        self.ask("--trail", "Queen", page=PAGE.replace("Marlborough", ""), code=6)

    def test_changed(self):
        self.ask(final=cli.SOURCE_URL + "/old", code=6)
        self.ask(page="Maintenance<!--" + PAGE + "--></html>", code=6)
        self.ask(page=PAGE.replace("km", "mi"), code=6)
        for old, new in [('<div class="ride-summary">', ''),
                         ('</html>', '<a rel="next"></a></html>'), ('</html>', '')]:
            with self.subTest(old=old):
                self.assertIn(old, PAGE)
                self.ask(page=PAGE.replace(old, new, 1), code=6)
        self.ask(page="", code=6)
        self.ask(page=PAGE + PAGE, code=6)

    def test_errors(self):
        self.ask("--region", "missing", code=2)
        self.ask("--trail", " ", code=2)
        self.ask("--trail", "missing", code=2)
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
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("trail tests failed")
    report["checks"].append("trail fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
