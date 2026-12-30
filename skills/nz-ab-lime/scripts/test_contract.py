#!/usr/bin/env python3
"""Check AB Lime product and charge tables without network access."""
from datetime import datetime
from contextlib import redirect_stdout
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
                patch.object(cli, "fetch_text", side_effect=[page]):
            clock.now.return_value = datetime(2026, 12, 24)
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_prices(self):
        data = self.ask()
        self.assertEqual(len(data["results"]), 14)
        self.assertEqual(data["meta"]["latest_data"], "2026-07-01")
        self.assertTrue(any("rebate" in n for n in data["meta"]["notes"]))
        row = self.ask("--query", "ag lime")["results"][1]
        self.assertEqual((row["band"], row["price"]), ("> 500 tonne", "$46.08 per tonne*"))
        bag = self.ask("--query", "25 kg")["results"][0]
        self.assertEqual(bag["price"], "$211.00 per tonne")
        row = self.ask("--query", "PHOSPHATE")["results"][0]
        self.assertIsNone(row["effective_from"])
        self.assertEqual(row["price"], "$30.00 minimum charge plus $9.00 per tonne over 10t")

    def test_changes(self):
        self.assertIn('400 days', self.ask(page=PAGE.replace('1 July 2026', '1 July 2025', 1))['meta']['scope'])
        for old, new in [('2026', '2027'),
                         ('Ag Lime', 'Knaprock'), ('excluding', 'including'),
                         ('<table>', '<a href="?page=2">More</a><table>'),
                         ('<table>', '<a rel="next"><table>'),
                         ('<table>', '<a rel = "next" href="?page=2">More</a><table>'), ('</html>', '')]:
            with self.subTest(old=old):
                self.ask(page=PAGE.replace(old, new, 1), code=6)
        self.ask(page="", code=6)

    def test_sizes_and_spelling(self):
        for term, price in (("25kg", "$211.00"), ("40 kg", "$120.00"), ("‘Ag Līme’ 500kg", "$98.50"),
                            ("1,000kg", "$73.50"), ("1000 kgs", "$73.50")):
            row, = self.ask("--query", term)["results"]
            self.assertEqual(row["price"], price + " per tonne")
        for term in ("AgLime", "ag lime", "ag–lime"):
            self.assertEqual(self.ask("--query", term)["meta"]["returned"], 5)
        self.assertEqual(self.ask("--query", "0–500 tonne")["meta"]["returned"], 2)
        self.ask("--query", "5kg", code=2)

    def test_partial(self):
        for old, new, skipped in (
            ("&gt; 500 tonne", "", "Ag Lime / > 500 tonne"),
            ("<td>1 tonne</td>", "", "Knaprock"),
            ("Knaprock", "", "row 3 (missing Knaprock)"),
            ("per tonne", "per bag", "Ag Lime / 0-500 tonne"),
            ("$46.08", "", "Ag Lime / > 500 tonne"),
            ("$9.00", "$", "Lime and Phosphate and/or Traces"),
            ("$42.50", "<del>$42.50</del>", "Pallets"),
        ):
            with self.subTest(old=old):
                doc = self.ask(page=PAGE.replace(old, new, 1))
                self.assertEqual(len(doc["results"]), 13)
                self.assertEqual(doc["meta"]["skipped"], [skipped])
                self.assertEqual(doc["meta"]["skipped_count"], 1)
                self.assertTrue(doc["meta"]["partial"])
        broken = PAGE.replace("$73.50 per tonne<br /> ", "")
        self.assertEqual(self.ask(page=broken)["meta"]["skipped"],
                         ["Bagged AgLime / " + band for band in cli.PRODUCTS["Bagged AgLime"]])
        self.assertEqual(self.ask(page=broken)["meta"]["skipped_count"], 3)
        self.assertEqual(self.ask(page=broken)["meta"]["total"], 11)
        self.ask("--query", "500kg", page=broken, code=6)
        self.ask(page=PAGE.replace("per tonne", "per bag"), code=6)

    def test_literal_substrings(self):
        for term, count in (("bagged agl", 3), ("40k", 1), ("kgs bulk", 2)):
            with self.subTest(term=term):
                self.assertEqual(self.ask("--query", term)["meta"]["returned"], count)
        page = PAGE.replace("Ag Lime", "Ag&nbsp;  Lime", 1)
        self.assertEqual(self.ask(page=page)["meta"]["total"], 14)

    def test_hours(self):
        block = ('<div><h3><strong>Christmas &amp; New Year Hours 2026-27&nbsp;</strong></h3>'
                 '<p>Monday - Closed</p><p>Tuesday - Lime &amp; Blends</p><p>&nbsp;</p></div>')
        page = PAGE.replace("</html>", block + "</html>")
        self.assertEqual(self.ask(page=page)["meta"]["holiday_hours"],
                         dict(heading="Christmas & New Year Hours 2026-27",
                              lines=["Monday - Closed", "Tuesday - Lime & Blends"]))
        self.assertIsNone(self.ask()["meta"]["holiday_hours"])
        archived = page.replace(block, "<!--" + block + "-->")
        self.assertIsNone(self.ask(page=archived)["meta"]["holiday_hours"])
        doc = self.ask(page=page.replace("Closed", "<s>Closed</s>"))
        self.assertIsNone(doc["meta"]["holiday_hours"])
        self.assertEqual(doc["meta"]["skipped"], ["Christmas & New Year Hours 2026-27"])
        with patch.object(cli, "read", return_value=self.ask(page=page.replace("$42.50", "unknown"))), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main([]), 0)
        self.assertIn("Partial. Skipped | 1 | Pallets", out.getvalue())
        self.assertIn("Christmas & New Year Hours 2026-27\nMonday - Closed", out.getvalue())

    def test_errors(self):
        for arg in ("zzz", " "):
            self.ask("--query", arg, code=2)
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


def check_redirects():
    url = cli.URL
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", canonical)) as response:
        assert cli.fetch_text(url) == "page"
        response.return_value = (b"page", "text/html", url.removesuffix("/") + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a different page")


if __name__ == "__main__":
    check_redirects()
    import nztime
    assert cli.NZ is nztime.NZ
    assert not cli.age_warning(400)
    assert "This price list is over 400 days old" in cli.age_warning(401)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("lime tests failed")
    report["checks"].append("lime fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
