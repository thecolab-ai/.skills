#!/usr/bin/env python3
"""Offline tests using trimmed copies of real MPI pages."""
import contextlib
import io
import json
import re
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import cli
import source
from source import Page, SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SNAPPER, OYSTER, EEL = ((FIXTURES / f"{n}-2025.html").read_text(encoding="utf-8") for n in ("snapper", "oyster", "eel"))
RULES = (FIXTURES / "rules.json").read_bytes()
NOW = "2026-12-22T00:00:00Z"
SPECIES = """for the 12 month period to 30/09/2027 <div>2 items</div><table id="ContentPlaceHolder2_ctl00_gv"><tr><th>Species Code</th><th>Name</th>
<th>Reported comm. catch (kg)</th><th>TACC (kg)</th><th>Cust. allow. (kg)</th><th>Rec. allow. (kg)</th></tr>
<tr><td><a href="/Page.aspx?pk=7&amp;sc=SNA">SNA</a></td><td>Snapper</td><td>1</td><td>2</td><td></td><td>0</td></tr>
<tr><td><a href="/Page.aspx?pk=7&amp;sc=PDO">PDO<sup>!</sup></a></td><td>Deepwater tuatua</td><td></td><td>2</td><td></td><td></td></tr></table>"""


class PageTests(unittest.TestCase):
    def test_stock_table(self):
        got = cli.parse_species(SNAPPER, "SNA")
        self.assertEqual((got["end"], got["latest"]), (date(2025, 9, 30), 2027))
        self.assertEqual(got["stocks"][0], {
            "stock_code": "SNA1", "own_fishing_year_starts": None, "name": "Snapper Auckland (East)", "reported_commercial_catch": 4534009,
            "commercial_limit_tacc": 4500000, "customary_allowance": 50000, "recreational_allowance": 3050000, "unit": "kg", "in_quota_system": True})
        self.assertEqual(got["total"]["reported_commercial_catch"], 7978086)

    def test_blank_is_missing_not_zero(self):
        stocks = {s["stock_code"]: s for s in cli.parse_species(SNAPPER, "SNA")["stocks"]}
        self.assertIsNone(stocks["SNA10"]["reported_commercial_catch"])
        self.assertIsNone(stocks["SNA3"]["customary_allowance"])
        self.assertIsNone(cli.number("Unknown"))
        self.assertEqual(cli.number("0"), 0)
        # The oyster page prints a total of 0 for allowances that it never gives.
        self.assertIsNone(cli.parse_species(OYSTER, "OYU")["total"]["recreational_allowance"])

    def test_oysters_are_counted_not_weighed(self):
        self.assertEqual(cli.parse_species(OYSTER, "OYU")["stocks"][0]["unit"], "number of oysters")
        self.assertEqual(cli.parse_species(SNAPPER.replace("(SNA)", "(SCA)").replace("SNA", "SCA"), "SCA")["stocks"][0]["unit"], "kg meat weight")

    def test_stock_with_its_own_fishing_year(self):
        got = cli.parse_species(EEL, "LFE")
        stock = cli.pick(got, "LFE13")
        self.assertEqual(stock["own_fishing_year_starts"], "February")
        self.assertEqual(cli.when(got["end"], stock), {"fishing_year_ends": None, "year_complete": None})
        self.assertIn("LFE13 has its own fishing year", " ".join(cli.year_notes(got, [stock])))

    def test_changed_pages_fail(self):
        for broken in (SNAPPER.replace("TACC (kg)", "Limit"), SNAPPER.replace(">4,534,009<", ">4,534,00<"), SNAPPER.replace(">4,534,009<", ">4.5m<"),
                       SNAPPER.replace(">4,534,009<", ">4,534,010<"), SNAPPER.replace("12 month period to", "year to"),
                       SNAPPER.replace("thousands of kgs", "tonnes"), SNAPPER.replace("thousands of kgs", "thousands of crates"),
                       SNAPPER.replace("</table>", ""), EEL.replace("start month of February", "note")):
            with self.assertRaises(SkillError) as caught:
                cli.parse_species(broken, "LFE" if "(LFE)" in broken else "SNA")
            self.assertEqual(caught.exception.code, 6)

    def test_dropped_row_is_noticed(self):
        with self.assertRaises(SkillError):
            cli.parse_species(re.sub(r'<tr class="ItemRow DataCellNum">.*?</tr>', "", SNAPPER, count=1, flags=re.S), "SNA")

    def test_unknown_species_page(self):
        with self.assertRaises(SkillError) as caught:
            cli.parse_species("<span>12 month period to </span>", "ZZZ")
        self.assertEqual(caught.exception.code, 2)

    def test_species_list(self):
        _, _, got = cli.parse_species_list(SPECIES)
        self.assertEqual([(s["species_code"], s["separate_fishing_year"]) for s in got], [("SNA", False), ("PDO", True)])
        with self.assertRaises(SkillError):
            cli.parse_species_list(SPECIES.replace("2 items", "170 items"))
        self.assertEqual(len(cli.parse_species_list(SPECIES.replace("2 items", "2 <strong>items</strong>"))[2]), 2)
        with self.assertRaises(SkillError):  # without the page's own count, a row in a new format would vanish
            cli.parse_species_list(SPECIES.replace("2 items", "").replace("sc=", "code=", 1))


class CommandTests(unittest.TestCase):
    def run_cli(self, body, *arguments: str, today: date = date(2026, 12, 22)) -> tuple:
        out = io.StringIO()
        with mock.patch.object(cli, "fetch", return_value=Page(body if isinstance(body, bytes) else body.encode(), NOW)), \
                mock.patch.object(cli, "nz_today", return_value=today), contextlib.redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())

    def test_stock(self):
        code, got = self.run_cli(SNAPPER, "stock", "sna1", "--year", "2025")
        self.assertEqual((code, got["results"][0]["year_complete"], got["meta"]["latest_data"]), (0, True, "fishing year ending 2025-09-30"))
        code, got = self.run_cli(SNAPPER, "stock", "SNA1", today=date(2025, 6, 1))
        self.assertFalse(got["results"][0]["year_complete"])
        self.assertTrue(got["meta"]["notes"][0].startswith("PART YEAR"))

    def test_total_over_different_fishing_years_has_no_end_date(self):
        """Regression: a total that included a February or April stock was dated 30 September and called complete."""
        code, got = self.run_cli(EEL, "catch", "LFE")
        record = got["results"][0]
        self.assertEqual((code, record["fishing_year_ends"], record["year_complete"]), (0, None, None))
        self.assertTrue(got["meta"]["latest_data"].startswith("year labelled"))
        self.assertIn("no single end date", got["meta"]["notes"][0])
        for stock in record["stocks"]:
            self.assertEqual(stock["fishing_year_ends"] is None, stock["own_fishing_year_starts"] is not None, stock)
        record = self.run_cli(SNAPPER, "catch", "SNA")[1]["results"][0]
        self.assertEqual((record["fishing_year_ends"], record["year_complete"]), ("2025-09-30", True))

    def test_unknown_and_high_seas_catch_is_named(self):
        """Regression: a species total said nothing about high-seas catch that MPI does not fully record."""
        got = self.run_cli(SNAPPER, "catch", "SNA")[1]
        record, notes = got["results"][0], " ".join(got["meta"]["notes"])
        self.assertEqual((record["stocks_with_incomplete_catch_records"], "SNAET" in record["stocks_without_a_catch_figure"]), (["SNAET"], True))
        self.assertIn("outside New Zealand waters are incomplete. That covers SNAET", notes)
        self.assertIn("outside New Zealand", " ".join(self.run_cli(SNAPPER, "stock", "SNAET")[1]["meta"]["notes"]))
        self.assertNotIn("outside New Zealand", " ".join(self.run_cli(SNAPPER, "stock", "SNA1")[1]["meta"]["notes"]))
        for stock, blank, high_seas in (("SNAET", True, True), ("SNA10", True, False), ("SNA1", False, False)):
            meta = self.run_cli(SNAPPER, "history", stock, "--from", "2025", "--to", "2025")[1]["meta"]
            self.assertEqual((meta["years_without_a_catch_figure"], meta["complete"]), ([2025] if blank else [], not blank))
            self.assertEqual("outside New Zealand" in " ".join(meta["notes"]), high_seas)

    def test_bad_input_is_an_error(self):
        for arguments in (("stock", "SNA99"), ("stock", "S"), ("catch", "SNAPPER"), ("catch", "SNA", "--year", "2030"), ("catch", "SNA", "--year", "1995"),
                          ("catch", "SNA", "--year", "2024"), ("history", "SNA1", "--from", "2025", "--to", "2020"), ("history", "SNA1", "--from", "2002", "--to", "2025")):
            self.assertEqual(self.run_cli(SNAPPER, *arguments)[0], 2, arguments)
        self.assertEqual(self.run_cli(SPECIES, "species", "zzz")[0], 2)

    def test_year_without_figures(self):
        blank = re.sub(r">[\d,]+</span>", "></span>", SNAPPER)
        blank = re.sub(r"</a>\s*</td>", "</a></td>", blank)
        # Regression: a year with every figure blank was refused, which hid the stocks and their caveats.
        code, got = self.run_cli(blank, "catch", "SNA")
        record, notes = got["results"][0], " ".join(got["meta"]["notes"])
        self.assertEqual((code, record["total"]["reported_commercial_catch"], len(record["stocks_without_a_catch_figure"])), (0, None, len(record["stocks"])))
        self.assertIn("SNAET", notes)
        self.assertIn("not zero", notes)
        self.assertFalse(self.run_cli(blank, "history", "SNA1", "--from", "2025", "--to", "2025")[1]["meta"]["complete"])

    def test_history_of_a_stock_with_its_own_year_has_no_end_date(self):
        """Regression: history gave the page's 30 September as the date of a stock that starts its year in another month."""
        for stock, latest in (("LFE13", "year labelled 2025 on the site"), ("LFE11", "fishing year ending 2025-09-30")):
            got = self.run_cli(EEL, "history", stock, "--from", "2025", "--to", "2025")[1]
            self.assertEqual(got["meta"]["latest_data"], latest)
        # Regression: the notes still gave the page's end date for such a stock.
        for today, running in ((date(2025, 6, 1), True), (date(2025, 12, 1), True), (date(2026, 12, 1), False)):
            for command in (("history", "LFE13", "--from", "2025", "--to", "2025"), ("stock", "LFE13")):
                notes = " ".join(self.run_cli(EEL, *command, today=today)[1]["meta"]["notes"])
                self.assertEqual(("2025-09-30" in notes, "LFE13 has its own fishing year" in notes, "does not say when that year ends" in notes), (False, True, running), (today, command))
            notes = " ".join(self.run_cli(EEL, "stock", "LFE11", today=today)[1]["meta"]["notes"])
            self.assertEqual(("PART YEAR" in notes, "own fishing year" in notes), (today < date(2025, 9, 30), False))

    def test_history_reports_missing_years(self):
        code, got = self.run_cli(SNAPPER, "history", "SNA1", "--from", "2025", "--to", "2025")
        self.assertEqual((code, got["meta"]["complete"], got["results"][0]["fishing_year"]), (0, True, 2025))

    def test_rules(self):
        code, got = self.run_cli(RULES, "rules", "--lat", "-36.6", "--lon", "175.05")
        self.assertEqual((code, len(got["results"])), (0, 2))
        scallop = [r for r in got["results"] if r["rule_id"] == "CFR0420"][0]
        self.assertEqual((scallop["season_start"], scallop["seasonal"], scallop["expires"]), ("15 July", True, None))
        self.assertIn("COMMERCIAL", got["meta"]["notes"][0])
        self.assertIn("no reuse licence", got["meta"]["licence"])
        code, got = self.run_cli(b'{"features": []}', "rules", "--lat", "-36.6", "--lon", "175.05")
        self.assertIn("never means fishing is allowed", got["meta"]["notes"][1])

    def test_species_filter_never_hides_a_closure(self):
        """Regression: MPI's code can name what is exempt, so --species SNA hid a rāhui that closed all fishing but kina."""
        first = json.loads(RULES)["features"][0]["attributes"]

        def rule(name, codes, closed=0, text="No person may take it"):
            return {"attributes": first | {"Identifier": name, "SpeciesCode": codes, "AllProhibited": closed, "ShortDescription": text, "LegalDescription": "", "SpecialConditions": None}}
        rules = json.dumps({"features": [rule("NRC1", "SUR", 1), rule("SHELL", "CRA, OYS", text="No shellfish (except rock lobsters)"), rule("ALL", " "), rule("MINE", "TRE, SNA"),
                                         rule("CFR0122", "CRB", text="All methods prohibited"), rule("SCALLOP", "SCA ", text="Taking of scallops prohibited")]}).encode()
        code, got = self.run_cli(rules, "rules", "--lat", "-41.115", "--lon", "174.855", "--species", "SNA")
        self.assertEqual((code, [(r["rule_id"], r["species_code_match"]) for r in got["results"]]), (0, [
            ("NRC1", "names other species"), ("MINE", "names this species"), ("ALL", "no species code"),
            ("CFR0122", "names other species"), ("SCALLOP", "names other species"), ("SHELL", "names other species")]))
        self.assertIn("can still apply", got["meta"]["notes"][-1])
        self.assertNotIn("species_code_match", self.run_cli(rules, "rules", "--lat", "-41.115", "--lon", "174.855")[1]["results"][0])

    def test_map_failures(self):
        point = ("--lat", "-36.6", "--lon", "175.05")
        self.assertEqual(self.run_cli(b'{"error": {"code": 400}}', "rules", *point)[0], 6)
        self.assertEqual(self.run_cli(RULES.replace(b"LegalDescription", b"Legal"), "rules", *point)[0], 6)
        self.assertEqual(self.run_cli(RULES.replace(b'{\n "features"', b'{"exceededTransferLimit": true, "features"'), "rules", *point)[0], 6)
        self.assertEqual(self.run_cli(b'{"features": []}', "areas", *point)[0], 2)
        self.assertEqual(self.run_cli(RULES, "rules", "--lat", "nan", "--lon", "1")[0], 2)

    def test_blocked_and_down_are_errors(self):
        for raised, code in ((source.nzfetch.Blocked("wall"), 4), (source.nzfetch.FetchError("down"), 5)):
            out = io.StringIO()
            with mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=raised), contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["catch", "SNA", "--json"]), code)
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
