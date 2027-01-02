#!/usr/bin/env python3
"""Offline tests with trimmed benchmarker files."""
import unittest

from offline_support import SourceFaults, ask, fixture, page_fixture

PAGE = "https://www.stats.govt.nz/experimental/business-performance-benchmarker/"
RATIOS = "https://www.stats.govt.nz/assets/Uploads/Business-performance-benchmarker/benchmark_ratios_all_industries-2025-anzsic-class.csv"
TOTALS = "https://www.stats.govt.nz/assets/Uploads/Business-performance-benchmarker/financial_all_industries-2025.csv"
REPLIES = {PAGE: page_fixture("page.json"), RATIOS: fixture("ratios.csv"), TOTALS: fixture("totals.csv")}


class Benchmarks(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = PAGE, REPLIES, ("ratios", "--industry", "H451100")

    def test_duplicate_year_cannot_overwrite_totals(self):
        changed = fixture("totals.csv").replace(b"Total_2024", b"Total_2023")
        self.assertEqual(ask({**REPLIES, TOTALS: changed}, "financials", "--industry", "H451100")[0], 6)

    def test_small_cafe_ratio(self):
        code, data = ask(REPLIES, "ratios", "--industry", "cafe or restaurant", "--size", "small", "--ratio", "gross profit")
        self.assertEqual(code, 0, data)
        [row] = data["results"]
        self.assertEqual((row["low"], row["median"], row["high"]), (0.58, 0.64, 0.69))
        self.assertEqual(row["turnover_band_nzd"], {"min": 249001, "max": 506000})
        self.assertEqual(data["meta"]["latest_data"], "2025 financial year")

    def test_not_available_is_null_but_zero_stays_zero(self):
        _, data = ask(REPLIES, "ratios", "--industry", "H440000", "--ratio", "stock")
        self.assertTrue(all(r["median"] is None and r["published"]["median"] == "n/a" for r in data["results"]))
        _, data = ask(REPLIES, "ratios", "--industry", "H451100", "--ratio", "wages", "--size", "micro")
        self.assertEqual(data["results"][0]["low"], 0)

    def test_totals_keep_units_and_accuracy(self):
        _, data = ask(REPLIES, "financials", "--industry", "H451100", "--year", "2025", "--variable", "income")
        [row] = data["results"]
        self.assertEqual((row["value"], row["unit"]), (8284, "NZD million"))
        self.assertIn("Caution", row["accuracy"])

    def test_confidential_and_suppressed_totals_are_null(self):
        marked = []
        for line in fixture("totals.csv").decode().splitlines()[1:]:
            if ",C," in line or ",S," in line:
                marked.append(line)
        self.assertTrue(marked)
        code = next(part for part in marked[0].split(",") if len(part) == 7 and part[1:].isdigit())
        _, data = ask(REPLIES, "financials", "--industry", code)
        hidden = [r for r in data["results"] if r["published"] in ("C", "S")]
        self.assertTrue(hidden and all(r["value"] is None for r in hidden))
        self.assertEqual(data["meta"]["warnings"], [])

    def test_industry_without_ratios_says_so(self):
        code, data = ask(REPLIES, "ratios", "--industry", "clubs hospitality")
        self.assertEqual(code, 2)
        self.assertIn("no ratios for H453000", data["error"]["message"])

    def test_unknown_values_are_errors(self):
        for args in (("ratios", "--industry", "zebra farming"), ("ratios", "--industry", "Z999999"), ("ratios", "--industry", "H451100", "--ratio", "karma"),
                     ("ratios", "--industry", "H451100", "--size", "huge"), ("financials", "--industry", "H451100", "--year", "1999")):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)

    def test_no_search_match_is_a_successful_empty_list(self):
        code, data = ask(REPLIES, "industries", "--words", "zebra")
        self.assertEqual((code, data["results"], data["meta"]["rows_found"]), (0, [], 0))

    def test_limit_is_reported(self):
        _, data = ask(REPLIES, "industries", "--limit", "1")
        self.assertFalse(data["meta"]["complete"])
        self.assertGreater(data["meta"]["rows_found"], 1)

    def test_one_odd_row_does_not_kill_the_answer(self):
        lines = fixture("totals.csv").decode().splitlines()
        body = "\n".join([*lines[:3], "broken,row", *lines[3:]]).encode()
        code, data = ask({**REPLIES, TOTALS: body}, "financials", "--industry", "H451100")
        self.assertEqual((code, data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 1, False))
        self.assertEqual(len(data["results"]), 18)

    def test_cut_short_or_renamed_files_are_errors(self):
        whole = fixture("ratios.csv")
        self.assertEqual(ask({**REPLIES, RATIOS: whole[:-12]}, "ratios", "--industry", "H451100")[0], 6)
        self.assertEqual(ask({**REPLIES, RATIOS: whole.replace(b"Value_median", b"Middle")}, "ratios", "--industry", "H451100")[0], 6)


if __name__ == "__main__":
    unittest.main()
