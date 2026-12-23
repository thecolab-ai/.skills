#!/usr/bin/env python3
"""Offline tests using a few rows of the official emission factor file."""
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
CSV = (FIXTURES / "factors.csv").read_bytes()
FILES = (FIXTURES / "files.html").read_text(encoding="utf-8")
NOW = "2026-12-22T00:00:00Z"


class ParserTests(unittest.TestCase):
    def test_rows_become_one_factor(self):
        factors = cli.parse_factors(CSV)
        petrol = [f for f in factors if f["activity"] == "Regular Petrol"][0]
        self.assertEqual((petrol["total"], petrol["unit"], petrol["category"]), (2.36143, "kg CO2-e per litre", "Fuel"))
        self.assertEqual(list(petrol["by_gas"]), ["carbon_dioxide", "methane", "nitrous_oxide"])
        cows = {f["section"]: f["total"] for f in factors if f["activity"] == "Dairy cattle"}
        self.assertEqual(cows, {"Agricultural soils (live stock)": 423.368, "Enteric fermentation": 2700.7, "Manure management": 248.146})

    def test_same_id_in_two_sections_is_kept_apart(self):
        self.assertEqual(len([f for f in cli.parse_factors(CSV) if f["id"].startswith("4812e53c")]), 2)

    def test_blank_values_stay_missing(self):
        got = [f for f in cli.parse_factors(CSV.replace(b",2.36143,", b",,")) if f["activity"] == "Regular Petrol"][0]
        self.assertIsNone(got["total"])

    def test_changed_files_fail(self):
        for old, new in ((b"EmissionFactor,", b"Factor,"), (b"GHG_TOTAL_KGCO2_e", b"GHG_ALL"), (b",2.36143,", b",about 2,"), (b",2.36143,", b",23.6143,"),
                         (b",litre,", b",,"), (b",2.36143,", b",2.36143,extra,")):
            self.assertIn(old, CSV)
            with self.assertRaises(SkillError) as caught:
                cli.parse_factors(CSV.replace(old, new))
            self.assertEqual(caught.exception.code, 6, (old, new))
        last = [line for line in CSV.splitlines(keepends=True) if b"GHG_TOTAL" in line][0]
        for broken in (CSV.replace(last, b"", 1), CSV + last, b"<html>", b"", CSV[:-30]):
            with self.assertRaises(SkillError):
                cli.parse_factors(broken)

    def test_files_page_gives_the_current_version(self):
        self.assertEqual(cli.parse_files(FILES), {"published": "2026-05-29", "version": "2026.2",
                                                  "url": "https://measuringemissionsguide.environment.govt.nz/files/emission_factors_2026_v2_long.csv"})
        newer = FILES.replace("2026.2", "2027.1").replace("factors_2026_v2_long", "factors_2027_v1_long")
        self.assertEqual(cli.parse_files(newer)["version"], "2027.1")
        for broken in (FILES.replace("_v2_long.csv", "_v2.csv"), FILES.replace("Historical downloads", "Older"), FILES.replace("2026-05-29", "May"), "<html>"):
            with self.assertRaises(SkillError):
                cli.parse_files(broken)


class CommandTests(unittest.TestCase):
    def run_cli(self, *arguments: str) -> tuple:
        out = io.StringIO()
        info, factors = cli.parse_files(FILES), cli.parse_factors(CSV)
        with mock.patch.object(cli, "load", return_value=(info, factors, NOW)), contextlib.redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())

    def notes(self, *arguments: str) -> str:
        return " ".join(self.run_cli(*arguments)[1]["meta"]["notes"])

    def test_search(self):
        code, got = self.run_cli("search", "dairy cattle", "--limit", "2")
        self.assertEqual((code, got["meta"]["total_matches"], got["meta"]["complete"]), (0, 3, False))
        self.assertEqual(got["meta"]["latest_data"], "version 2026.2, published 2026-05-29")
        self.assertEqual(self.run_cli("search", "unobtainium")[0], 2)
        self.assertEqual(self.run_cli("search", "petrol", "--category", "nope")[0], 2)
        self.assertEqual(self.run_cli("search", " ")[0], 2)

    def test_warnings_fit_the_factor(self):
        self.assertIn("per animal per year", self.notes("search", "dairy cattle"))
        self.assertIn("per kilogram of nitrogen", self.notes("search", "urea"))
        self.assertIn("not a carbon credit", self.notes("search", "pinus radiata"))
        self.assertIn("radiative forcing", self.notes("search", "freight flights"))
        self.assertNotIn("per animal", self.notes("search", "regular petrol"))

    def test_factor_and_categories(self):
        self.assertEqual(self.run_cli("factor", "520C3A4D-5ba0-45d7-85b5-8d10e0b25c96")[1]["results"][0]["activity"], "Regular Petrol")
        self.assertEqual(self.run_cli("factor", "x")[0], 2)
        self.assertIn("Fuel", [r["category"] for r in self.run_cli("categories")[1]["results"]])

    def test_factor_without_a_total_is_not_complete(self):
        """Regression: a factor whose total was blank was called complete, with nothing said."""
        blank = cli.parse_factors(CSV.replace(b",2.36143,", b",,"))
        for command in (("factor", "520c3a4d-5ba0-45d7-85b5-8d10e0b25c96"), ("search", "regular petrol")):
            for factors, complete in ((blank, False), (cli.parse_factors(CSV), True)):
                out = io.StringIO()
                with mock.patch.object(cli, "load", return_value=(cli.parse_files(FILES), factors, NOW)), contextlib.redirect_stdout(out):
                    self.assertEqual(cli.main([*command, "--json"]), 0)
                meta = json.loads(out.getvalue())["meta"]
                self.assertEqual((meta["complete"], "no total for Regular Petrol" in " ".join(meta["notes"])), (complete, not complete))

    def test_short_file_and_blocked_host(self):
        def fetch(url, **_):
            return Page(FILES.encode() if url == cli.FILES else CSV, NOW)

        with mock.patch.object(cli, "fetch", fetch), mock.patch.object(cli, "remember"), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["search", "petrol", "--json"]), 6)
        self.assertIn("incomplete", json.loads(out.getvalue())["error"]["message"])
        with mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=source.nzfetch.Blocked("wall")), \
                mock.patch.object(source, "_cache_file", return_value=Path("/nonexistent/x")), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["categories", "--json"]), 4)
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
