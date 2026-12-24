#!/usr/bin/env python3
"""Offline tests with trimmed Stats NZ trade files. No network, no waiting."""
from __future__ import annotations

import contextlib
import html
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]

import cli  # noqa: E402
import nzfetch  # noqa: E402

FIXTURES = HERE.parent / "tests" / "fixtures"
MONTHLY = "https://www.stats.govt.nz/assets/Large-datasets/OMT-datasets/OMT-datasets-November-2026/Exports/Nov_2026_Exports_HS10_by_Country.csv"
YEARLY = "https://www3.stats.govt.nz/HS10_by_Country/2025_Exports_HS10_by_Country.zip"
YEARLY_IMPORTS = "https://www3.stats.govt.nz/HS10_by_Country/2025_Imports_HS10_by_Country.zip"
PORT = "https://www3.stats.govt.nz/HS10_by_country/2026_HS10_by_Country_by_Port.zip"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def page(content: str) -> bytes:
    data = html.escape(json.dumps({"PageBlocks": [{"Content": content}]}))
    return f'<div id="pageViewData" data-value="{data}"></div>'.encode()


def damaged_zip(body: bytes, member: str) -> bytes:
    """The same ZIP with an intact directory but one member's compressed data damaged, which raises zlib.error."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(body)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        offset = target.getinfo(member).header_offset + 30 + len(member)
    broken = bytearray(out.getvalue())
    broken[offset] = 0xFF
    return bytes(broken)


def zipped(**members: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, text in members.items():
            archive.writestr(name + ".csv", text)
    return out.getvalue()


class TradeTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.requests: list[str] = []
        self.bodies = {
            cli.PAGE_URL: page(fixture("page-content.html")),
            MONTHLY: fixture("month-exports.csv").encode(),
            YEARLY: zipped(x=fixture("year-exports.csv")),
            YEARLY_IMPORTS: zipped(x=fixture("year-imports.csv")),
            PORT: self.port_zip(),
        }
        for patch in (
            mock.patch.dict(os.environ, {"XDG_CACHE_HOME": folder.name}),
            mock.patch("time.sleep"),
            mock.patch.object(nzfetch, "fetch_bytes", self.serve),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def port_zip(skip: str = "") -> bytes:
        text = fixture("port-exports.csv")
        names = {"Sep": "202609", "Oct": "202610", "Nov": "202611"}
        return zipped(**{
            f"{name}_2026_Exports_HS10_by_Country_by_Port": text.replace("202611", number) for name, number in names.items() if name != skip
        })

    def serve(self, url: str, **_options) -> tuple[bytes, str, str]:
        self.requests.append(url)
        if url not in self.bodies:
            raise nzfetch.FetchError(f"HTTP 404 from {url}")
        return self.bodies[url], "text/csv", url

    def run_cli(self, *argv: str) -> tuple[int, dict]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
        return code, json.loads(out.getvalue())

    def test_explicit_empty_filters_never_widen_trade_or_change_the_period(self):
        for args in (
            ("trade", "--product", "lamb", "--country", ""),
            ("trade", "--flow", "exports", "--product", ""),
            ("trade", "--flow", "exports", "--words", "   "),
            ("trade", "--product", "lamb", "--from", ""),
            ("trade", "--product", "lamb", "--to", ""),
            ("trade", "--product", "lamb", "--year", "0"),
            ("farm", "--month", ""),
            ("codes", "--flow", "exports", "--words", "   "),
            ("codes", "--product", "lamb", "--year", "0"),
        ):
            with self.subTest(args=args):
                code, data = self.run_cli(*args)
                self.assertEqual((code, len(data["results"])), (2, 0))
                self.assertEqual(self.requests, [])

    def test_lamb_leaves_out_sheep_excluding_lamb(self):
        code, data = self.run_cli("trade", "--product", "lamb", "--by", "country")
        self.assertEqual(code, 0, data)
        first = data["results"][0]
        self.assertEqual((first["country"], first["value_nzd"], first["quantity"]), ("China, People's Republic of", 72919747, 7783904))
        self.assertEqual((first["quantity_unit"], first["average_value_nzd_per_unit"]), ("kilograms", 9.368))
        self.assertEqual((first["status"], first["provisional"], first["period"]), ("Provisional", True, "2026-11"))
        self.assertEqual(data["meta"]["hs_codes"], ["0204420001"])
        self.assertIn("not a farm-gate, saleyard", data["meta"]["average_value_note"])
        self.assertEqual(data["meta"]["seasonal_adjustment"], "Not seasonally adjusted")
        self.assertEqual(self.requests, [cli.PAGE_URL, MONTHLY])

    def test_milk_fat_leaves_out_other_milk_fats(self):
        """Regression: the preset is named for two products but also added up a third."""
        kinds = {"0405900001": "anhydrous milk fat", "0405900005": "ghee", "0405900009": "other than anhydrous milk fat or ghee"}
        text = "Dairy produce; fats and oils derived from milk (other than butter or dairy spreads), "
        self.assertEqual([c for c, d in kinds.items() if cli.PRODUCTS["milk-fat"].matches(c, text + d)], ["0405900001", "0405900005"])

    def test_same_month_a_year_earlier(self):
        code, data = self.run_cli("farm", "--product", "lamb", "--product", "mutton", "--product", "venison")
        lamb, mutton, venison = data["results"]
        self.assertEqual((lamb["value_nzd"], lamb["year_earlier"]["value_nzd"]), (115282586, 98583377))
        self.assertEqual((lamb["year_earlier"]["period"], lamb["year_earlier"]["provisional"]), ("2025-11", False))
        self.assertEqual(mutton["value_nzd"], 21558553)
        self.assertIsNone(venison["value_nzd"], "no record must not become zero")
        self.assertIn("confidential", venison["status"])
        self.assertEqual(data["meta"]["products_without_records"], ["venison"])

    def test_port_and_country_files_agree(self):
        monthly = self.run_cli("trade", "--product", "butter")[1]["results"][0]
        port = self.run_cli("trade", "--product", "butter", "--months", "3")[1]["results"]
        self.assertIn(PORT, self.requests)
        self.assertEqual([r["period"] for r in port], ["2026-09", "2026-10", "2026-11"])
        self.assertEqual(port[-1]["value_nzd"], monthly["value_nzd"])

    def test_mixed_units_have_no_quantity_or_average(self):
        row = self.run_cli("trade", "--product", "dairy", "--by", "total")[1]["results"][0]
        self.assertEqual((row["quantity"], row["average_value_nzd_per_unit"], row["quantity_units"]), (None, None, ["kilograms", "litres"]))

    def test_all_goods_counts_confidential_items(self):
        data = self.run_cli("trade", "--flow", "exports", "--country", "australia", "--by", "total")[1]
        self.assertEqual((data["results"][0]["value_nzd"], data["meta"]["complete"]), (19764 + 36488 + 13108948 + 3802666, True))

    def test_withheld_values_are_not_called_complete(self):
        content = fixture("page-content.html").replace("Oct_2026_Exports_HS10_by_Country.csv", "gone.csv")
        self.bodies[cli.PAGE_URL] = page(content)
        data = self.run_cli("trade", "--flow", "exports", "--from", "2026-10", "--by", "total")[1]
        self.assertIs(data["meta"]["complete"], False)
        self.assertIn("too low", data["meta"]["withheld_note"])

    def test_a_value_withheld_in_full_is_not_zero(self):
        """Regression: a code with every value withheld came back as NZ$0."""
        for argv in (("trade", "--by", "total"), ("trade", "--by", "country"), ("trade", "--by", "code")):
            when = ("--from", "2026-09", "--to", "2026-09")
            self.bodies[PORT] = self.port_zip()
            code, data = self.run_cli(*argv, "--flow", "exports", "--hs", "9809000000", *when)
            self.assertEqual(code, 0, data)
            self.assertTrue(data["results"])
            for row in [*data["results"], data["meta"]["total"]]:
                self.assertEqual((row["value_nzd"], bool(row["records_with_value_withheld"])), (None, True), row)
                self.assertEqual((row["value_status"], row["status"]), ("withheld", "Provisional"))
            self.assertIn("withheld by Stats NZ", cli.show(data["meta"]["total"]))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main([*argv, "--flow", "exports", "--hs", "9809000000", *when])
            self.assertNotIn("NZ$0", out.getvalue())

    def test_withheld_values_of_another_country_do_not_count(self):
        """Regression: China's complete total was called too low because of values withheld for Australia."""
        self.bodies[PORT] = self.port_zip()
        when = ("--flow", "exports", "--from", "2026-09", "--to", "2026-09", "--by", "total")
        for country, complete, status in (("China", True, "published"), ("Australia", False, "partly withheld, too low")):
            code, data = self.run_cli("trade", *when, "--country", country)
            self.assertEqual((code, data["meta"]["complete"], "withheld_note" in data["meta"]), (0, complete, not complete), country)
            self.assertEqual(data["results"][0]["value_status"], status)

    def test_code_list_says_which_values_are_withheld(self):
        self.bodies[PORT] = self.port_zip()
        with mock.patch.object(cli, "months_for", return_value=["2026-09"]):
            code, data = self.run_cli("codes", "--flow", "exports", "--hs", "9809000000")
        self.assertEqual(code, 0, data)
        self.assertEqual([(r["value_nzd"], r["value_status"]) for r in data["results"]], [(None, "withheld")])

    def test_missing_month_fails(self):
        self.bodies[PORT] = self.port_zip(skip="Oct")
        code, data = self.run_cli("trade", "--product", "butter", "--months", "3")
        self.assertEqual(code, 6)
        self.assertIn("2026-10", data["error"]["message"])

    def test_month_missing_from_the_download_page_fails(self):
        """October has no monthly file and no port file covers it. No answer may leave it out quietly."""
        content = fixture("page-content.html").replace("2026_HS10_by_Country_by_Port.zip", "unrecognised.zip")
        self.assertIn("Nov_2026_Exports", content)
        content = content.replace("Oct_2026_Exports_HS10_by_Country.csv", "gone.csv")
        self.bodies[cli.PAGE_URL] = page(content)
        for argv in (("--from", "2025-12", "--to", "2026-11"), ("--from", "2026-10", "--to", "2026-10"), ("--months", "2"), ("--year", "2026")):
            for by in ("total", "month", "country", "code"):
                with self.subTest(argv=argv, by=by):
                    code, data = self.run_cli("trade", "--product", "butter", *argv, "--by", by)
                    self.assertEqual((code, data["results"]), (6, []))
                    self.assertIn("2026-10", data["error"]["message"])
                    self.assertNotIn("2026-11", data["error"]["message"])
        self.assertEqual(self.run_cli("farm", "--month", "2026-10")[0], 6)
        self.assertEqual(self.run_cli("codes", "--product", "butter")[0], 6)

    def test_months_split_between_the_port_and_monthly_files(self):
        """The port file can lag a month behind. Each month is then read once, from whichever file has it."""
        self.assertIn("January 2026 to November 2026", fixture("page-content.html"))
        lagging = fixture("page-content.html").replace("January 2026 to November 2026", "January 2026 to October 2026")
        self.bodies[cli.PAGE_URL] = page(lagging)
        code, data = self.run_cli("trade", "--product", "butter", "--from", "2026-09", "--to", "2026-11", "--by", "month")
        self.assertEqual((code, [r["period"] for r in data["results"]]), (0, ["2026-09", "2026-10", "2026-11"]), data)
        listed = cli.parse_page(page(lagging).decode())["exports"]
        months = [f"2026-{m:02d}" for m in range(1, 12)]
        for confidential in (False, True):
            planned = cli.plan(listed, months, confidential)
            self.assertEqual(sorted(m for _, wanted in planned for m in wanted), months)
            self.assertEqual({f.kind for f, wanted in planned if "2026-11" in wanted}, {"month"})
        with self.assertRaisesRegex(cli.SourceError, "covering 2026-12"):
            cli.plan(listed, [*months, "2026-12"], False)

    def test_whole_year_missing_from_the_download_page_fails(self):
        listed = cli.parse_page(page(fixture("page-content.html")).decode())
        listed["exports"].append(cli.TradeFile("x", 2023, [f"2023-{m:02d}" for m in range(1, 13)], "", "year"))
        listed["exports"] = [f for f in listed["exports"] if f.year != 2024]
        with mock.patch.object(cli, "load_files", return_value=listed):
            code, data = self.run_cli("trade", "--product", "butter", "--from", "2023-11", "--to", "2025-12", "--by", "total")
        self.assertEqual(code, 6)
        self.assertIn("2024-01", data["error"]["message"])

    def test_part_year_is_not_called_complete(self):
        self.bodies[PORT] = zipped(**{
            f"{name}_2026_Exports_HS10_by_Country_by_Port": fixture("port-exports.csv").replace("202611", f"2026{i:02d}")
            for i, name in enumerate(cli.MONTHS[:11], 1)
        })
        data = self.run_cli("trade", "--product", "butter", "--year", "2026", "--by", "total")[1]
        self.assertEqual((data["meta"]["complete"], data["meta"]["months_not_published"]), (False, ["2026-12"]))

    def test_month_without_records_is_listed(self):
        text = fixture("year-exports.csv")
        self.bodies[YEARLY] = zipped(x="\n".join(line for line in text.splitlines() if not line.startswith("202511,0405")))
        code, data = self.run_cli("trade", "--product", "butter", "--from", "2025-11", "--to", "2025-12")
        self.assertEqual((code, data["results"][0]["value_nzd"], data["meta"]["months_without_records"]), (0, None, ["2025-11"]))
        self.assertIs(data["meta"]["complete"], False, "no record can mean confidential")
        data = self.run_cli("farm", "--product", "butter")[1]
        self.assertEqual((data["meta"]["products_without_records"], data["meta"]["complete"]), (["butter"], False), "a year-earlier gap counts")
        self.assertIs(self.run_cli("farm", "--product", "lamb")[1]["meta"]["complete"], True)

    def test_code_totals_name_the_months_they_leave_out(self):
        """Regression: a code's total was called complete although some months had no record, or were not out yet."""
        text = fixture("year-exports.csv")
        self.bodies[YEARLY] = zipped(x="\n".join(line for line in text.splitlines() if not line.startswith("202511,0405")))
        with mock.patch.object(cli, "months_for", return_value=["2025-11", "2025-12"]):
            for argv in (("codes",), ("trade", "--by", "code", "--months", "2"), ("trade", "--by", "country", "--months", "2")):
                code, data = self.run_cli(*argv, "--product", "butter", "--limit", "500")
                self.assertEqual((code, data["meta"]["complete"]), (0, False), argv)
                self.assertTrue(all(row["months_without_records"] == ["2025-11"] for row in data["results"]), argv)
            self.assertEqual(self.run_cli("codes", "--product", "butter")[1]["meta"]["months_not_published"], [])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["codes", "--product", "butter"])
            self.assertIn("[no record in 2025-11]", out.getvalue())
        with mock.patch.object(cli, "months_for", return_value=["2026-11"]):
            data = self.run_cli("codes", "--product", "butter")[1]
        self.assertEqual((data["meta"]["months_not_published"], data["meta"]["complete"]), (["2026-12"], False))

    def test_changed_files_fail(self):
        text = fixture("month-exports.csv")
        for name, body in {
            "renamed value": text.replace("Total Exports ($NZD fob)", "Value"),
            "renamed code": text.replace("Harmonised System Code", "Item"),
            "blank value": text.replace('"103,328,108","9,829,806",Prov', ',"9,829,806",Prov'),
            "text value": text.replace('"103,328,108","9,829,806",Prov', 'n/a,"9,829,806",Prov'),
            "web page": "<html>Sorry</html>",
        }.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                self.bodies[MONTHLY] = body.encode()
                self.assertEqual(self.run_cli("trade", "--product", "butter")[0], 6)
        self.bodies[MONTHLY] = text.encode()
        self.assertEqual(self.run_cli("trade", "--product", "butter", "--to", "2025-12")[0], 0)
        whole = self.bodies[YEARLY]
        for broken in (b"PK not a zip", damaged_zip(whole, zipfile.ZipFile(io.BytesIO(whole)).namelist()[0])):
            self.bodies[YEARLY] = broken
            with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                code, data = self.run_cli("trade", "--product", "butter", "--to", "2025-12")
            self.assertEqual(code, 6)
            self.assertIn("could not be read", data["error"]["message"])
        self.bodies[cli.PAGE_URL] = page("<p>Moved</p>")
        with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
            self.assertEqual(self.run_cli("trade", "--product", "butter")[0], 6)

    def test_bad_input(self):
        for argv, words in {
            ("trade", "--product", "unicorn"): "no preset",
            ("trade", "--hs", "0204"): "--flow",
            ("trade", "--flow", "exports", "--hs", "020"): "digits",
            ("trade", "--flow", "exports", "--hs", "9999"): "no exports records",
            ("trade", "--product", "lamb", "--country", "Atlantis"): "Atlantis",
            ("trade", "--product", "lamb", "--to", "2031-01"): "out of range",
            ("trade", "--product", "lamb", "--year", "2025", "--months", "2"): "not a mix",
            ("trade", "--product", "lamb", "--by", "colour"): "invalid choice",
            ("codes",): "give --words",
        }.items():
            with self.subTest(argv):
                code, data = self.run_cli(*argv)
                self.assertEqual(code, 2)
                self.assertIn(words, data["error"]["message"])

    def test_limit_keeps_the_full_total(self):
        data = self.run_cli("trade", "--product", "lamb", "--by", "country", "--limit", "1")[1]
        self.assertEqual((data["meta"]["rows_found"], data["meta"]["rows_returned"], data["meta"]["complete"]), (3, 1, False))
        self.assertEqual(data["meta"]["total"]["value_nzd"], 115282586)

    def test_import_columns(self):
        row = self.run_cli("trade", "--product", "urea", "--from", "2025-11", "--to", "2025-11")[1]["results"][0]
        self.assertGreater(row["value_nzd"], 0)
        self.assertEqual(row["flow"], "imports")

    def test_stale_source_is_flagged(self):
        with mock.patch.object(cli.nztime, "now") as clock:
            clock.return_value.date.return_value = date(2027, 6, 1)
            data = self.run_cli("trade", "--product", "lamb")[1]
        self.assertIn("7 months ago", data["meta"]["warning"])

    def test_outage_and_rate_limit(self):
        with mock.patch.object(nzfetch, "fetch_bytes", side_effect=nzfetch.RateLimited("busy", retry_after="60")):
            code, data = self.run_cli("trade", "--product", "lamb")
        self.assertEqual((code, data["error"]["type"], data["error"]["retry_after"], data["results"]), (4, "blocked", "60", []))

    def test_shared_pacing_module_matches_stats_nz(self):
        other = HERE.parents[1] / "stats-nz" / "scripts" / "polite.py"
        if other.is_file():
            self.assertEqual((HERE / "polite.py").read_bytes(), other.read_bytes())


if __name__ == "__main__":
    unittest.main()
