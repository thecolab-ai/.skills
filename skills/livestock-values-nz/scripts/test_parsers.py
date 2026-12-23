#!/usr/bin/env python3
"""Offline tests using trimmed Inland Revenue determinations."""
import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest import mock

import cli
import source
from source import Page, SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
MARKET, OLD, COSTS = ((FIXTURES / f"{n}.html").read_text(encoding="utf-8") for n in ("market-2026", "market-2012", "costs-2026"))
NOW = "2026-12-22T00:00:00Z"
GONE = SkillError(5, "network error: HTTP 404 from https://example.invalid")


class ParserTests(unittest.TestCase):
    def test_market_values_keep_their_breed_group(self):
        got = cli.parse(MARKET, cli.MARKET, 2026)
        self.assertEqual((len(got["rows"]), got["misprint"], got["date_made"]), (53, True, "26 May 2026"))
        heifers = {r["livestock"]: r["value"] for r in got["rows"] if r["class"] == "Rising two-year heifers"}
        self.assertEqual(heifers, {"Beef cattle": 1959.0, "Dairy cattle": 2598.0})
        hinds = {r["group"]: r["value"] for r in got["rows"] if r["class"] == "Mixed-age hinds"}
        self.assertEqual(hinds, {"Red deer, wapiti, elk and related crossbreeds": 612.0, "Other breeds": 450.0})
        self.assertEqual({r["measure"] for r in got["rows"]}, {"national average market value"})
        self.assertEqual(got["rows"][0]["income_year"], "2025-26")

    def test_older_layout(self):
        got = cli.parse(OLD, cli.MARKET, 2012)
        self.assertEqual((len(got["rows"]), got["misprint"], got["date_made"]), (65, False, None))
        jersey = [r for r in got["rows"] if r["group"] == "Jersey and other dairy cattle"]
        self.assertEqual((len(jersey), jersey[0]["livestock"], jersey[0]["value"]), (6, "Dairy cattle", 955.0))

    def test_standard_costs(self):
        got = cli.parse(COSTS, cli.COST, 2026)
        self.assertEqual(len(got["rows"]), 16)
        self.assertEqual(got["rows"][0]["value"], 41.4)

    def test_changed_pages_fail(self):
        for old, new in (("Classes of Livestock", "Group"), ("National Standard Cost $", "Price $"), ("188.00", "about 188"),
                         ("Rising two-year heifers", "Rising one-year heifers"), (">Pigs<", "><"), ("Determination 2026", "Determination 2025"), ("income year", "tax year"),
                         ("Ewe hoggets", "")):
            self.assertIn(old, MARKET)
            with self.assertRaises(SkillError) as caught:
                cli.parse(MARKET.replace(old, new), cli.MARKET, 2026)
            self.assertEqual(caught.exception.code, 6, (old, new))
        for page, measure, year in ((MARKET, cli.COST, 2026), (COSTS, cli.MARKET, 2026), (MARKET, cli.MARKET, 2025), ("<html>", cli.COST, 2026)):
            with self.assertRaises(SkillError):
                cli.parse(page, measure, year)

    def test_blank_value_is_missing(self):
        rows = cli.parse(MARKET.replace("188.00", ""), cli.MARKET, 2026)["rows"]
        self.assertEqual((len(rows), rows[0]["class"], rows[0]["value"], rows[1]["group"]), (53, "Ewe hoggets", None, None))

    def test_misprinted_names_still_match(self):
        self.assertEqual(cli.simple("Rising two-year and older stage (non-breeding)"), cli.simple("Rising two-year and older stags (non-breeding)"))
        self.assertEqual(cli.simple("Bucks (on-breeding)/wethers over one year"), cli.simple("Bucks (non-breeding)/wethers over one year"))
        self.assertEqual(cli.simple("Rising 2 year"), "rising two year")


class CommandTests(unittest.TestCase):
    def run_cli(self, pages: dict, *arguments: str) -> tuple:
        def fetch(url, **_):
            for ending, page in pages.items():
                if url.endswith(ending):
                    if isinstance(page, Exception):
                        raise page
                    return Page(page.encode(), NOW)
            raise GONE

        out = io.StringIO()
        with mock.patch.object(cli, "fetch", fetch), mock.patch.object(cli, "remember"), mock.patch.object(cli, "nz_year", return_value=2027), \
                contextlib.redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())

    def test_every_answer_says_it_is_a_tax_value(self):
        for command, pages in (("values", {"namv-2026": MARKET}), ("costs", {"nsc-2026": COSTS})):
            code, got = self.run_cli(pages, command)
            self.assertEqual(code, 0)
            self.assertTrue(got["meta"]["notes"][0].startswith("TAX VALUE, NOT A SALE PRICE"))
            self.assertIn("No 2027 determination was found", " ".join(got["meta"]["notes"]))
        self.assertIn("heads this column 'National Standard Cost'", " ".join(self.run_cli({"namv-2026": MARKET}, "values")[1]["meta"]["notes"]))

    def test_filters(self):
        code, got = self.run_cli({"namv-2026": MARKET}, "values", "--year", "2026", "--type", "sheep", "--class", "Mixed age ewes")
        self.assertEqual((code, [r["value"] for r in got["results"]]), (0, [237.0]))
        self.assertEqual(self.run_cli({"namv-2026": MARKET}, "values", "--class", "llama")[0], 2)
        for year in ("2011", "2028", "2025"):
            self.assertEqual(self.run_cli({"namv-2026": MARKET}, "values", "--year", year)[0], 2, year)

    def test_history_reports_missing_years(self):
        pages = {"namv-2026": MARKET, "determination-2012": OLD}
        code, got = self.run_cli(pages, "history", "--class", "mixed-age ewes", "--from", "2025", "--to", "2026")
        self.assertEqual((code, got["meta"]["complete"], len(got["results"])), (0, False, 1))
        self.assertTrue(got["meta"]["notes"][0].startswith("PARTIAL: no matching figure for 2025"))
        self.assertEqual(self.run_cli(pages, "history", "--class", "alpaca", "--from", "2026", "--to", "2026")[0], 2)
        self.assertEqual(self.run_cli(pages, "history", "--class", "ewes", "--from", "2026", "--to", "2012")[0], 2)

    def test_class_without_a_figure_is_not_complete(self):
        """Regression: a class listed with a blank value was called complete, with nothing said."""
        for command in (("values", "--year", "2026"), ("history", "--from", "2026", "--to", "2026")):
            for page, complete in ((MARKET.replace("188.00", ""), False), (MARKET, True)):
                got = self.run_cli({"namv-2026": page}, *command, "--class", "Ewe hoggets")[1]
                self.assertEqual((got["meta"]["complete"], "no figure: Ewe hoggets (2026)" in got["meta"]["notes"][0]), (complete, not complete))

    def test_outage_is_not_a_missing_year(self):
        down = SkillError(5, "network error: timed out")
        self.assertEqual(self.run_cli({"namv-2026": down}, "history", "--class", "ewes", "--from", "2026", "--to", "2026")[0], 5)
        with mock.patch.object(source, "_cache_file", return_value=Path("/nonexistent/x")), \
                mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=source.nzfetch.Blocked("wall")), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["costs", "--year", "2019", "--json"]), 4)
        self.assertEqual(json.loads(out.getvalue())["results"], [])


def passed() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromName(__name__)
    out = io.StringIO()
    result = unittest.TextTestRunner(stream=out).run(suite)
    if not result.wasSuccessful():
        import sys
        print(out.getvalue(), file=sys.stderr)
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    unittest.main()
