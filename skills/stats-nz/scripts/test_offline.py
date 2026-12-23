#!/usr/bin/env python3
"""Offline tests with trimmed Stats NZ files. No network, no waiting."""
from __future__ import annotations

import contextlib
import html
import io
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]

import cli  # noqa: E402
import nzfetch  # noqa: E402

FIXTURES = HERE.parent / "tests" / "fixtures"
CATALOGUE = "https://www.stats.govt.nz/large-datasets/csv-files-for-download/"
CARDS = "/assets/electronic-card-transactions-november-2026.zip"
FILES = {
    "Consumers price index: September 2026 quarter – index numbers – CSV": "/assets/cpi.csv",
    "Gross domestic product: September 2026 quarter – CSV": "/assets/gdp.csv",
    "Electronic card transactions: November 2026 – CSV": CARDS,
    "Greenhouse gas emissions (industry and household): June 2026 quarter – intensity – CSV": "/assets/intensity.csv",
    "Greenhouse gas emissions (industry and household): June 2026 quarter – CSV": "/assets/industry.csv",
    "Greenhouse gas emissions by region (industry and household): Year ended 2025 – CSV": "/assets/region.csv",
    "Research and development survey: 2025 – CSV": "/assets/rnd.csv",
}


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def catalogue(files: dict[str, str] = FILES) -> bytes:
    documents = [
        {"Title": title, "DocumentLink": link, "DocumentExtension": link.rsplit(".", 1)[1], "DocumentSize": "1 KB"} for title, link in files.items()
    ]
    data = html.escape(json.dumps({"PageBlocks": [{"BlockDocuments": documents}]}))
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


def zipped(text: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("table.csv", text)
    return out.getvalue()


SERIES_HEADER = "Series_reference,Period,Data_value,STATUS,UNITS,Subject,Group,Series_title_1\n"


class Offline(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.waits: list[float] = []
        cli.polite._last_request.clear()
        self.requests: list[str] = []
        self.bodies: dict[str, bytes] = {
            CATALOGUE: catalogue(),
            "/assets/cpi.csv": (SERIES_HEADER + "CPIQ.SE9A,2026.06,1360,FINAL,Index,CPI,CPI All Groups,All groups\nCPIQ.SE9A,2026.09,1368,FINAL,Index,CPI,CPI All Groups,All groups\n").encode(),
            "/assets/gdp.csv": (SERIES_HEADER + "SNEQ.X,2026.09,1,FINAL,Dollars,GDP,Chain volume,Total\n").encode(),
            CARDS: zipped(fixture("cards.csv")),
            "/assets/industry.csv": fixture("emissions-industry.csv").encode(),
            "/assets/region.csv": fixture("emissions-region.csv").encode(),
            "/assets/rnd.csv": b"Variable,Year,Value\nSpend,2025,1\n",
        }
        patches = [
            mock.patch.dict(os.environ, {"XDG_CACHE_HOME": folder.name}),
            mock.patch("time.sleep", self.waits.append),
            mock.patch.object(nzfetch, "fetch_bytes", self.serve),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def serve(self, url: str, **_options) -> tuple[bytes, str, str]:
        self.requests.append(url)
        body = self.bodies.get(url) or self.bodies.get(url.replace("https://www.stats.govt.nz", ""))
        if body is None:
            raise nzfetch.FetchError(f"HTTP 404 from {url}")
        return body, "text/csv", url

    def run_cli(self, *argv: str) -> tuple[int, dict]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                code = cli.main([*argv, "--json"])
            except SystemExit as stop:
                code = stop.code
        text = out.getvalue()
        return code, json.loads(text) if text else {"stderr": err.getvalue()}


class SeriesTests(Offline):
    def test_card_series_outside_cpi_and_gdp(self):
        """Regression: this id failed with 'not found in wired CPI/GDP CSV releases'."""
        code, data = self.run_cli("series", "ECTQ.S4AXP", "--limit", "2")
        self.assertEqual(code, 0, data)
        match = data["matches"][0]
        self.assertEqual([(o["period"], o["value"]) for o in match["observations"]], [("2026.06", 29.6), ("2026.09", 28.9)])
        self.assertEqual(match["observations"][0]["units"], "Percent")
        self.assertIs(match["observations"][0]["provisional"], False)
        self.assertEqual(match["seasonal_adjustment"], "Not seasonally adjusted")
        self.assertEqual(data["meta"]["latest_data"], "2026.09")

    def test_a_file_cut_off_part_way_is_an_error(self):
        """Regression: the CPI and food price reader took a last row that stopped early as one with blank figures."""
        with mock.patch.object(cli.polite, "fetch", return_value=mock.Mock(body=(SERIES_HEADER + "CPIQ.SE9A,2026.09").encode(), final_url="x")), \
                contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stop:
            cli.fetch_csv_rows("https://www.stats.govt.nz/x.csv")
        self.assertEqual(stop.exception.code, 6)
        self.assertIn("broken row", err.getvalue())
        # A quote that is never closed takes the rows after it into one cell.
        body = (SERIES_HEADER + 'CPIQ.SE9A,"2026.09\nCPIQ.SE9A,2026.12\n').encode()
        with mock.patch.object(cli.polite, "fetch", return_value=mock.Mock(body=body, final_url="x")), \
                contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stop:
            cli.fetch_csv_rows("https://www.stats.govt.nz/x.csv")
        self.assertEqual(stop.exception.code, 6)
        self.assertIn("invalid CSV", err.getvalue())

    def test_old_output_fields_stay(self):
        code, data = self.run_cli("series", "cpiq.se9a", "--limit", "1")
        self.assertEqual(code, 0)
        self.assertEqual((data["source"], data["series_id"], data["matches"][0]["dataset_key"]), ("Stats NZ", "CPIQ.SE9A", "cpi"))
        self.assertLessEqual({"period", "value", "status", "units"}, set(data["matches"][0]["observations"][0]))

    def test_columns_are_found_by_name(self):
        rows = fixture("cards.csv").splitlines()
        moved = "\n".join(",".join([*line.split(",", 3)[1:3], line.split(",")[0], line.split(",", 3)[3]]) for line in rows)
        self.bodies[CARDS] = zipped(moved)
        code, data = self.run_cli("series", "ECTQ.S4AXP", "--limit", "1")
        self.assertEqual((code, data["matches"][0]["observations"][0]["value"]), (0, 28.9))

    def test_renamed_columns_fail(self):
        for old, new in (("Data_value", "Amount"), ("Period", "When"), ("Series_reference", "Id")):
            with self.subTest(old), tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                self.bodies[CARDS] = zipped(fixture("cards.csv").replace(old, new, 1))
                code, data = self.run_cli("series", "ECTQ.S4AXP")
                self.assertEqual((code, data["error"]["type"]), (6, "schema_failure"))

    def test_a_damaged_zip_fails(self):
        # Regression: damaged data inside an intact ZIP crashed with zlib.error.
        self.bodies[CARDS] = damaged_zip(self.bodies[CARDS], "table.csv")
        code, data = self.run_cli("series", "ECTQ.S4AXP")
        self.assertEqual((code, data["error"]["type"]), (6, "schema_failure"))

    def test_missing_period_is_reported(self):
        self.bodies[CARDS] = zipped("\n".join(line for line in fixture("cards.csv").splitlines() if ",2025.12," not in line))
        code, data = self.run_cli("series", "ECTQ.S4AXP")
        self.assertEqual(code, 0)
        self.assertEqual(data["matches"][0]["missing_periods"], ["2025.12"])
        self.assertIs(data["meta"]["complete"], False)

    def test_every_period_asked_for_must_be_there(self):
        """Regression: gaps were looked for only between the rows left after the date filter."""
        def ask(gone: str, *bounds: str, series: str = "ECTM.S1GA1"):
            self.bodies[CARDS] = zipped("\n".join(line for line in fixture("cards.csv").splitlines() if not line.startswith(f"{series},{gone},")))
            with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                code, data = self.run_cli("series", series, *bounds)
            self.assertEqual(code, 0, data)
            return data["matches"][0]["missing_periods"], data["meta"]["complete"], "range_note" in data["meta"]

        autumn = ("--from", "2026-09", "--to", "2026-11")
        self.assertEqual(ask("none", *autumn), ([], True, False))
        self.assertEqual(ask("2026.10", *autumn), (["2026.10"], False, False))
        self.assertEqual(ask("2026.10", "--from", "2026-10", "--to", "2026-11"), (["2026.10"], False, False))
        self.assertEqual(ask("2026.11", *autumn), ([], False, True))
        self.assertEqual(ask("2026.09", *autumn), ([], False, True))
        self.assertEqual(ask("2026.09", "--from", "2026-10"), ([], True, False))
        self.assertEqual(ask("2026.10", "--limit", "1"), ([], True, False))
        quarters = {"series": "ECTQ.S4AXP"}
        self.assertEqual(ask("2025.12", "--from", "2025-12", "--to", "2026-09", **quarters), (["2025.12"], False, False))
        self.assertEqual(ask("2025.12", "--from", "2025-06", "--to", "2025-12", **quarters), (["2025.12"], False, False))
        self.assertEqual(ask("none", "--from", "2025-01", "--to", "2026-11", **quarters), ([], True, False))
        self.assertEqual(ask("none", "--from", "2025", "--to", "2026", **quarters), ([], False, True))

    def test_frequency_comes_from_the_id_unless_the_periods_disagree(self):
        gaps = cli.releases.find_gaps
        self.assertEqual(gaps("ECTM.X", ["2026.01", "2026.03"]), ["2026.02"])
        self.assertEqual(gaps("SNCA.X", ["2023.03", "2025.03"]), ["2024.03"])
        self.assertEqual(gaps("ABCQ.X", ["2026.01", "2026.02", "2026.04"]), ["2026.03"])
        self.assertEqual(gaps("ECTM.X", ["2026.01"]), [])

    def test_unknown_ids_and_dates(self):
        self.assertEqual(self.run_cli("series", "ECTQ.NOPE")[1]["error"]["type"], "invalid_input")
        self.assertIn("prefix ZZZQ", self.run_cli("series", "ZZZQ.S1")[1]["error"]["message"])
        self.assertIn("covers 2024.12 to 2026.09", self.run_cli("series", "ECTQ.S4AXP", "--from", "2030")[1]["error"]["message"])

    def test_bad_dates_and_catalogue_failures_are_typed(self):
        self.assertEqual(self.run_cli("series", "ECTQ.S4AXP", "--to", "2026-13")[1]["error"]["code"], 2)
        self.bodies[CATALOGUE] = b"<html>New design</html>"
        for command in (("series", "ECTQ.S4AXP"), ("releases",), ("emissions", "--by", "region")):
            with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                self.assertEqual(self.run_cli(*command)[1]["error"]["type"], "schema_failure")
        with mock.patch.object(nzfetch, "fetch_bytes", side_effect=nzfetch.Blocked("wall")), \
                tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
            self.assertEqual(self.run_cli("series", "ECTQ.S4AXP")[1]["error"]["type"], "blocked")

    def test_malformed_dates_are_typed_before_any_request(self):
        for bad in ("2026-9", "2026.9", "2026.1", "2026-13", "2026-00", "2026-09-99", "2026-02-30", "2026.09-12", "2026-9-12", "2026.9-12", "2026/09", "26-09", "", " 2026", "2026-09-", "next"):
            for flag in ("--from", "--to"):
                for command in (("series", "ECTQ.S4AXP"), ("cpi",), ("fpi",), ("gdp",), ("emissions", "--by", "region"), ("farm", "stock")):
                    with self.subTest(bad=bad, flag=flag, command=command):
                        code, data = self.run_cli(*command, f"{flag}={bad}")
                        self.assertEqual((code, data.get("error", {}).get("type")), (2, "invalid_input"))
        for bad in ("2025.03", "2025-03-15"):
            for command in (("emissions", "--by", "industry"), ("farm", "stock"), ("infoshare", "get", "Any table")):
                self.assertEqual(self.run_cli(*command, f"--from={bad}")[1]["error"]["type"], "invalid_input", (command, bad))
        for start, end in (("2026-06", "2025-06"), ("2025-03-29", "2025-03-01")):
            code, data = self.run_cli("series", "ECTQ.S4AXP", "--from", start, "--to", end)
            self.assertEqual((code, data["error"]["type"]), (2, "invalid_input"))
        self.assertEqual(self.requests, [])
        for good in ("2026", "2026-06", "2026.06", "2026-06-30"):
            code, data = self.run_cli("series", "ECTQ.S4AXP", "--from", "2026.03", "--to", good)
            self.assertEqual((code, data["matches"][0]["observations"][-1]["period"]), (0, "2026.09" if good == "2026" else "2026.06"))

    def test_limit_that_cuts_a_date_range_is_not_complete(self):
        code, data = self.run_cli("series", "ECTQ.S4AXP", "--from", "2025", "--limit", "2")
        match = data["matches"][0]
        self.assertEqual((code, len(match["observations"]), match["observations_in_range"], data["meta"]["complete"]), (0, 2, 7, False))
        self.assertIs(self.run_cli("series", "ECTQ.S4AXP", "--from", "2025")[1]["meta"]["complete"], True)
        self.assertIs(self.run_cli("series", "ECTQ.S4AXP", "--limit", "2")[1]["meta"]["complete"], True)

    def test_a_series_with_a_blank_figure_is_not_complete(self):
        lines = fixture("cards.csv").splitlines()
        at = max(i for i, line in enumerate(lines) if line.startswith("ECTQ.S4AXP,"))
        cells = lines[at].split(",")
        cells[2] = ""
        lines[at] = ",".join(cells)
        self.bodies[CARDS] = zipped("\n".join(lines))
        data = self.run_cli("series", "ECTQ.S4AXP", "--limit", "2")[1]
        self.assertEqual((data["meta"]["complete"], len(data["matches"][0]["unavailable_periods"])), (False, 1), data)

    def test_search_does_not_skip_a_broken_row(self):
        self.bodies[CARDS] = zipped(fixture("cards.csv").rstrip() + "\nECTQ.S4AXP,2026.12")
        code, data = self.run_cli("series-search", "debit card proportion", "--release", "cards")
        self.assertEqual((code, data["error"]["type"]), (6, "schema_failure"))

    def test_release_without_series_is_an_error(self):
        code, data = self.run_cli("series-search", "spend", "--release", "research and development")
        self.assertEqual((code, data["error"]["code"]), (6, 6))

    def test_dropped_release_is_not_called_unknown_series(self):
        self.bodies[CATALOGUE] = catalogue({k: v for k, v in FILES.items() if "card" not in k})
        self.assertEqual(self.run_cli("series", "ECTQ.S4AXP")[0], 6)

    def test_search_reports_files_it_could_not_read(self):
        code, data = self.run_cli("series-search", "debit card proportion")
        self.assertEqual((code, [r["series_id"] for r in data["results"]]), (0, ["ECTQ.S4AXP"]))
        self.assertIs(data["meta"]["complete"], False)
        self.assertTrue(data["meta"]["files_not_searched"])
        code, data = self.run_cli("series-search", "debit card proportion", "--release", "cards")
        self.assertIs(data["meta"]["complete"], True)
        self.assertEqual((data["results"][0]["first_period"], data["results"][0]["last_period"]), ("2024.12", "2026.09"))

    def test_adjustment_labels(self):
        for title, want in {
            "Rents - Actual rentals for housing - Flow": "Not stated in the file",
            "Hours Seasonally Adjusted and Trend Series - Total - Trend": "Trend",
            "Series, GDP(P), Chain volume, Seasonally adjusted, Total": "Seasonally adjusted",
            "Series, GDP(P), Chain volume, Actual, Total": "Not seasonally adjusted",
        }.items():
            self.assertEqual(cli.releases.adjustment(title), want)

    def test_october_without_its_zero(self):
        self.assertEqual([cli.releases.tidy_period(p) for p in ("2025.1", "2025.01", "2026Q3")], ["2025.10", "2025.01", "2026.09"])


class PaceTests(Offline):
    def test_ten_seconds_between_requests_and_cache(self):
        self.run_cli("series", "ECTQ.S4AXP")
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(len(self.waits), 1)
        self.assertGreater(self.waits[0], 9)
        first = self.run_cli("series", "ECTQ.S4AXP")[1]["meta"]["retrieved_at"]
        self.assertEqual(len(self.requests), 2, "a second run must use the cache")
        self.assertTrue(first.endswith("Z"))

    def test_pace_is_shared_between_processes(self):
        with cli.polite.paced(CATALOGUE):
            pass
        cli.polite._last_request.clear()  # what a new process would start with
        with cli.polite.paced(CATALOGUE):
            pass
        self.assertGreater(self.waits[-1], 9)


class EmissionsTests(Offline):
    def test_region_totals_and_overlap(self):
        code, data = self.run_cli("emissions", "--by", "region")
        self.assertEqual(code, 0)
        self.assertEqual([(r["region"], r["value"]) for r in data["results"][:2]], [("Waikato", 13970.37), ("Auckland", 11336.38)])
        self.assertEqual({r["row_type"] for r in data["results"]}, {"total"})
        self.assertIn("Never add", data["meta"]["totals_note"])
        self.assertEqual((data["results"][0]["period"], data["results"][0]["period_type"]), ("2025", "year ended"))

    def test_quarterly_keeps_actual_and_adjusted_apart(self):
        code, data = self.run_cli("emissions", "--by", "industry")
        self.assertEqual({r["seasonal_adjustment"] for r in data["results"]}, {"Actual", "Seasonally adjusted"})
        self.assertEqual({r["period"] for r in data["results"]}, {"2026-06"})
        rows = self.run_cli("emissions", "--by", "industry", "--industry", "all", "--seasonal", "actual")[1]["results"]
        self.assertEqual({r["industry"]: r["row_type"] for r in rows}["Agriculture"], "part")
        self.assertEqual({r["industry"]: r["row_type"] for r in rows}["Agriculture, forestry, and fishing"], "subtotal")

    def test_missing_year_is_reported(self):
        code, data = self.run_cli("emissions", "--by", "region", "--region", "Auckland", "--industry", "all")
        self.assertEqual(code, 0)
        self.assertIs(data["meta"]["complete"], False)
        self.assertEqual(data["meta"]["missing"], [{"series": "Auckland, Government and defence, education and health care", "missing_periods": ["2025"]}])

    def test_period_missing_from_the_whole_file_is_reported(self):
        text = fixture("emissions-industry.csv").splitlines()
        self.assertIn(",", text[1])
        older = [line.replace("2026.06", "2025.12") for line in text[1:] if "2026.06" in line]
        self.bodies["/assets/industry.csv"] = "\n".join([text[0], *[t for t in text[1:] if "2026.06" in t], *older]).encode()
        code, data = self.run_cli("emissions", "--by", "industry", "--from", "2025-12")
        self.assertEqual((code, data["meta"]["complete"]), (0, False))
        self.assertEqual({p for gap in data["meta"]["missing"] for p in gap["missing_periods"]}, {"2026-03"})

    def test_a_range_past_the_end_of_the_file_is_not_complete(self):
        text = fixture("emissions-industry.csv")
        ask = ("emissions", "--by", "industry", "--from", "2026-03", "--to", "2026-06")
        before = self.run_cli(*ask)[1]["meta"]
        self.assertNotIn("range_note", before)
        self.bodies["/assets/industry.csv"] = "\n".join(line for line in text.splitlines() if "2026.06" not in line).encode()
        with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
            code, data = self.run_cli(*ask)
        self.assertEqual((code, data["meta"]["complete"]), (0, False))
        self.assertIn("only 2026-03 to 2026-03", data["meta"]["range_note"])
        self.assertNotIn("range_note", self.run_cli("emissions", "--by", "region", "--from", "2025", "--to", "2025-12")[1]["meta"])
        self.assertIn("range_note", self.run_cli("emissions", "--by", "region", "--from", "2025", "--to", "2026")[1]["meta"])

    def test_asking_for_more_periods_than_the_file_has_is_not_complete(self):
        """Regression: --last 25 returned the 19 years there are and said complete."""
        ask = ("emissions", "--by", "region", "--region", "Auckland")
        self.assertIs(self.run_cli(*ask)[1]["meta"]["complete"], True)
        code, data = self.run_cli(*ask, "--last", "99")
        self.assertEqual((code, data["meta"]["complete"]), (0, False))
        self.assertIn("of the 99 periods asked for", data["meta"]["range_note"])

    def test_renamed_column_and_new_units_fail(self):
        for old, new in (("data_val", "amount"), ("Kilotonnes", "Tonnes")):
            with self.subTest(old), tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                self.bodies["/assets/region.csv"] = fixture("emissions-region.csv").replace(old, new).encode()
                self.assertEqual(self.run_cli("emissions", "--by", "region")[0], 6)

    def test_bad_choices(self):
        self.assertIn("several", self.run_cli("emissions", "--by", "region", "--region", "nelso")[1]["error"]["message"])
        self.assertEqual(self.run_cli("emissions", "--by", "region", "--region", "Atlantis")[0], 2)
        self.assertEqual(self.run_cli("emissions", "--by", "industry", "--region", "Otago")[0], 2)
        self.assertEqual(self.run_cli("emissions", "--by", "region", "--from", "2040")[0], 2)


class InfoshareTests(Offline):
    def setUp(self) -> None:
        super().setUp()
        self.table = fixture("infoshare-final.csv")
        self.forms: list[str] = []
        self.search_page = fixture("infoshare-search.html")
        self.select_page = fixture("infoshare-select.html")

    def serve(self, url: str, **options) -> tuple[bytes, str, str]:
        form = (options.get("data") or b"").decode()
        self.forms.append(form)
        if "btnGo.x" in form:
            return self.table.encode(), "text/csv", url
        if "btnOptions.x" in form:
            page = '<input type="hidden" name="__VIEWSTATE" value="s" /><input name="ctl00$MainContent$cbShowStatusFlags" />'
            return page.encode(), "text/html", url
        body = self.search_page if not form or "btnSearch.x" in form else self.select_page
        return body.encode(), "text/html", url

    def stock(self, *extra: str) -> tuple[int, dict]:
        return self.run_cli("farm", "stock", "--region", "waikato", "--region", "Southland", "--item", "Total Beef Cattle", "--item", "sheep", *extra)

    def test_farm_stock(self):
        code, data = self.stock()
        self.assertEqual(code, 0, data)
        self.assertEqual(len(data["results"]), 12)
        last = data["results"][-1]
        self.assertEqual((last["period"], last["Regions"], last["Observations"], last["value"]), ("2025", "Southland Region", "Total Sheep", 3043981))
        self.assertEqual((last["units"], last["status"], last["provisional"]), ("Number", "Final", False))
        self.assertEqual(data["meta"]["last_updated"], "16 April 2026 10:45am")
        self.assertIn("cbShowStatusFlags=on", self.forms[-1])
        self.assertEqual(len(self.waits), 4, "five form steps, each paced")

    def test_provisional_flags_and_unavailable_cells(self):
        rows, info = cli.infoshare.parse_table_csv(
            fixture("infoshare-flagged.csv"),
            [["Total New Zealand"], ["Number", "Weight"], ["Total Kill"], ["Cows - Dairy", "Total All Sheep"]],
            ["Regional Councils", "Unit", "Kill Type", "Observations"], ["2025M10", "2026M09", "2026M10"],
        )
        self.assertEqual((rows[0]["value"], rows[0]["status"], rows[0]["provisional"]), (28707, "Provisional", True))
        self.assertEqual((rows[2]["value"], rows[2]["available"], rows[2]["status"]), (None, False, "Not available"))

    def test_missing_period_fails(self):
        self.table = "\n".join(line for line in self.table.splitlines() if not line.startswith("2024"))
        code, data = self.stock()
        self.assertEqual(code, 6)
        self.assertIn("2024", data["error"]["message"])

    def test_period_the_table_does_not_offer_is_reported(self):
        self.assertEqual(cli.infoshare.absent_periods(["2023", "2025"]), ["2024"])
        self.assertEqual(cli.infoshare.absent_periods(["2025M11", "2026M02"]), ["2025M12", "2026M01"])
        self.assertEqual(cli.infoshare.absent_periods(["2025Q4", "2026Q2", "2026Q1"]), [])
        self.table = "\n".join(line for line in self.table.splitlines() if not line.startswith("2024"))
        self.select_page = re.sub(r"<option[^>]*>2024\s*</option>", "", self.select_page)
        code, data = self.stock("--from", "2023")
        self.assertEqual((code, data["meta"]["missing_periods"], data["meta"]["complete"]), (0, ["2024"], False))

    def test_gap_at_the_edge_of_the_range_is_reported(self):
        self.table = "\n".join(line for line in self.table.splitlines() if not line.startswith(("2023", "2024")))
        self.select_page = re.sub(r"<option[^>]*>2024\s*</option>", "", self.select_page)
        for bounds, missing in ((("--from", "2024", "--to", "2025"), ["2024"]), (("--from", "2025"), []), (("--last", "1"), []), (("--from", "2024", "--last", "3"), ["2024"])):
            code, data = self.stock(*bounds)
            self.assertEqual((code, len(data["results"]), data["meta"]["missing_periods"], data["meta"]["complete"]), (0, 4, missing, not missing), bounds)

    def test_a_count_the_dates_cannot_fill_is_said(self):
        """Regression: --from hid that --last asked for more periods than there are."""
        self.select_page = re.sub(r"<option[^>]*>2022\s*</option>", "", self.select_page)
        for bounds, words in ((("--from", "2023", "--last", "500"), "of the 500 periods asked for from 2023;"), (("--to", "2025", "--last", "500"), "asked for to 2025;")):
            code, data = self.stock(*bounds)
            self.assertEqual((code, data["meta"]["complete"]), (0, False), bounds)
            self.assertIn(words, data["meta"]["range_note"])

    def test_a_range_past_the_end_of_the_table_is_not_complete(self):
        self.table = "\n".join(line for line in self.table.splitlines() if not line.startswith(("2023", "2024")))
        for bounds, note in ((("--from", "2025", "--to", "2025"), False), (("--from", "2025", "--to", "2026"), True), (("--from", "2025"), False)):
            code, data = self.stock(*bounds)
            self.assertEqual((code, "range_note" in data["meta"], data["meta"]["complete"]), (0, note, not note), bounds)

    def test_a_limit_that_cuts_nothing_does_not_hide_a_short_range(self):
        self.select_page = re.sub(r"<option[^>]*>2022\s*</option>", "", self.select_page)
        everything = self.table
        for bounds, note in ((("--from", "2000", "--last", "1"), True), (("--last", "1"), False), (("--last", "99"), True), ((), False), (("--to", "2025", "--last", "1"), False), (("--from", "2000", "--last", "99"), True), (("--from", "2000"), True)):
            newest_only = "\n".join(line for line in everything.splitlines() if not line.startswith(("2023", "2024")))
            self.table = newest_only if bounds[-1:] == ("1",) else everything
            code, data = self.stock(*bounds)
            self.assertEqual(code, 0, data)
            meta = data["meta"]
            self.assertEqual(("range_note" in meta, meta["complete"]), (note, not note), bounds)

    def test_a_blank_figure_is_not_complete(self):
        """Regression: a row with no figure in it was counted as part of a complete answer."""
        self.assertIn("3043981", self.table)
        self.table = self.table.replace("3043981", "..")
        code, data = self.stock("--from", "2023", "--to", "2025")
        meta = data["meta"]
        self.assertEqual((code, meta["complete"], meta["missing_periods"], meta["unavailable_value_count"]), (0, False, [], 1))
        self.assertEqual(meta["unavailable_values"], ["2025, Southland Region, Total Sheep"])

    def test_a_year_on_its_own_starts_in_january(self):
        """Regression: --from 2025 was read as the month before January, so a table that starts then looked short."""
        info = {"table_reference": "", "last_updated": "", "units": "", "footnotes": []}
        page = mock.Mock(url="u", text=cli.infoshare.FIELD + "cbShowStatusFlags", content_type="text/csv", retrieved_at="2026-12-22T00:00:00Z")
        for labels, starts in ((["2025M1", "2025M2"], {"2025": False, "2025-01": False, "2024-12": True, "2024": True}),
                               (["2025Q1", "2025Q2"], {"2025": False, "2025-01": False, "2024-12": True, "2024": True}),
                               (["2025", "2026"], {"2025": False, "2024": True})):
            time = mock.Mock(options=[(label, label) for label in labels], field="lbVariableOptions")
            for start, note in starts.items():
                with mock.patch.multiple(cli.infoshare, open_table=lambda *_, **__: (mock.Mock(title="t", path="p"), page, [time]), hidden_fields=lambda _page: [],
                                         request=lambda *_: page, parse_table_csv=lambda *_: ([], info), choose=lambda *_: []):
                    meta = cli.infoshare.get_table("t", {}, start=start)["meta"]
                self.assertEqual(("range_note" in meta, meta["complete"]), (note, not note), (labels, start))

    def test_unpadded_period_is_not_a_false_gap(self):
        self.assertEqual(cli.infoshare.absent_periods(["2025M8", "2025M9", "2025M10", "2025M12"]), ["2025M11"])
        self.assertEqual(cli.infoshare.absent_periods(["2025M08", "2025M9", "2025M10"]), [])

    def test_changed_headings_fail(self):
        for old, new in (("Total Sheep", "Total Goats"), ('"Table information:"', '"Info"'), ("1378422", "about a million")):
            with self.subTest(old):
                self.table = fixture("infoshare-final.csv").replace(old, new, 1)
                self.assertEqual(self.stock()[0], 6)

    def test_choices_are_never_guessed(self):
        self.assertIn("several", self.run_cli("farm", "stock", "--region", "Nelson")[1]["error"]["message"])
        self.assertIn("no choice", self.run_cli("farm", "stock", "--region", "Atlantis")[1]["error"]["message"])
        code, data = self.run_cli("infoshare", "get", "Variable by Regional Council (Annual-Jun)", "--select", "Regions=all")
        self.assertIn("choose at least one 'Observations'", data["error"]["message"])
        self.assertEqual(self.run_cli("infoshare", "get", "Another table")[0], 2)
        self.assertEqual(self.stock("--from", "2050")[0], 2)

    def test_search_states(self):
        code, data = self.run_cli("infoshare", "search", "sheep")
        self.assertEqual((code, data["meta"]["tables_found"], data["results"][0]["path"]), (0, 1, "Industry sectors\\Agriculture - AGR"))
        self.search_page = '<input type="hidden" name="__VIEWSTATE" value="s" />Your search did not return any results.'
        self.assertEqual(self.run_cli("infoshare", "search", "zzz")[1]["meta"]["tables_found"], 0)
        self.search_page = '<input type="hidden" name="__VIEWSTATE" value="s" />New design'
        self.assertEqual(self.run_cli("infoshare", "search", "zzz")[0], 6)

    def test_a_discontinued_table_that_search_lists_can_be_opened(self):
        """Regression: `search --discontinued` gave names that `options` and `get` said did not exist."""
        listed, empty = self.search_page, '<input type="hidden" name="__VIEWSTATE" value="s" />Your search did not return any results.'

        def serve(url, **options):
            form = (options.get("data") or b"").decode()
            if "btnSearch.x" in form:
                self.search_page = listed if "cbIncludeDiscontinued" in form else empty
            return self.serve(url, **options)
        with mock.patch.object(nzfetch, "fetch_bytes", serve):
            code, data = self.run_cli("infoshare", "options", "Variable by Regional Council (Annual-Jun)")
            self.assertEqual(code, 0, data)
            self.assertEqual(self.stock()[0], 2)  # `farm` means today's figures, never an old table

    def test_a_table_is_found_despite_an_ampersand_or_a_long_list(self):
        """Regression: Infoshare finds nothing for words with "&", and only the first page of results was read."""
        title = "Price Index by P,M&E Item (Base Dec.79) (Discontinued) (Qrtly-Mar/Jun/Sep/Dec)"
        table = lambda name, page: cli.infoshare.TableRef(name, "path", "date", f"{page}-{name}")
        lists = {1: [table("Price Index by Port", 1)], 2: [table(title, 2)], 3: [table("Price Index by Post", 3)]}
        asked, opened = [], []

        def form(_page, words, _mode, _discontinued):
            asked.append(words)
            return mock.Mock(text=1)

        def post(_page, target):
            opened.append(target)
            return mock.Mock(text=int(target) if target.isdigit() else target)
        with mock.patch.multiple(cli.infoshare, request=mock.Mock(), _search_form=form, postback=post,
                                 parse_search=lambda number: (3, lists[number], {n: str(n) for n in lists}),
                                 parse_variables=lambda _text: ("group", title, [])):
            self.assertEqual(cli.infoshare.open_table(title)[0].title, title)
        self.assertEqual((asked, opened), (["Price Index by P,M"], ["2", "2-" + title]))

    def test_ended_session_is_an_outage(self):
        with mock.patch.object(nzfetch, "fetch_bytes", lambda url, **_: (b"", "text/html", url + "?RedirectReason=fatal_error")):
            code, data = self.run_cli("infoshare", "search", "sheep")
        self.assertEqual((code, data["error"]["type"]), (5, "upstream_unavailable"))


if __name__ == "__main__":
    unittest.main()
