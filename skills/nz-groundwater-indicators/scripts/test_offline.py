#!/usr/bin/env python3
"""Offline tests with the 2024 edition's chart tables and trimmed trend rows."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture

LIST = "https://www.stats.govt.nz/indicators/?categoryFiltersID=1625&topicFiltersID=1903"
PAGE = "https://www.stats.govt.nz/indicators/groundwater-quality-data-to-2024/"
TRENDS = ("https://www.stats.govt.nz/assets/Uploads/Environment-indicators-2025/Groundwater-quality-Data-to-2024/"
          "Download-data/trend-direction-all-measures-2004-2024.csv")
REPLIES = {LIST: page_fixture("list.json"), PAGE: page_fixture("page.json"), TRENDS: fixture("trends.csv")}


class Groundwater(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("trends", "--measure", "nitrate")

    def test_newest_indicator_without_link_cannot_be_ignored(self):
        newest = json.loads(fixture("list.json"))
        newest["PaginatedBlockPages"].insert(0, {"Title": "Groundwater quality: Data to 2026"})
        self.assertEqual(ask({**REPLIES, LIST: page(newest)}, "rates")[0], 6)

    def test_data_period_is_not_the_edition_year(self):
        body = fixture("trends.csv").replace(b"2004-2024", b"2003-2023")
        _, data = ask({**REPLIES, TRENDS: body}, *self.ARGS)
        self.assertEqual(data["meta"]["latest_data"], "March 2023")

    def test_missing_trend_is_incomplete(self):
        body = b"\n".join(line for line in fixture("trends.csv").splitlines() if b"Nitrate,Indeterminate" not in line)
        _, data = ask({**REPLIES, TRENDS: body}, *self.ARGS)
        self.assertFalse(data["meta"]["complete"])

    def test_missing_nitrate_finding_is_incomplete(self):
        body = REPLIES[PAGE].replace(b"42.7 percent", b"42.7%")
        _, data = ask({**REPLIES, PAGE: body}, "reference-ranges")
        self.assertFalse(data["meta"]["complete"])

    def test_unreadable_rates_are_not_an_empty_list(self):
        raw = json.loads(fixture("page.json"))
        chart = next(b for b in raw["PageBlocks"] if "rate of change" in b.get("GraphHeading", "").lower())
        chart["SeriesData"][0]["GraphCsvData"] = "Measure,Min,Q1,Median,Q3,Max\nUnknown,1,2,3,4,5"
        self.assertEqual(ask({**REPLIES, PAGE: page(raw)}, "rates")[0], 6)

    def test_nitrate_limit(self):
        code, data = ask(REPLIES, "thresholds", "--measure", "Nitrate")
        self.assertEqual(code, 0, data)
        [row] = data["results"]
        self.assertEqual((row["sites_exceeding"], row["sites_assessed"], row["percent"], row["limit"], row["limit_unit"]), (146, 1173, 12.4, "11.3", "mg/L"))
        self.assertEqual((data["meta"]["period"], data["meta"]["latest_data"]), ("April 2019 to March 2024", "March 2024"))

    def test_kinds_and_real_zero(self):
        _, data = ask(REPLIES, "thresholds")
        self.assertEqual(len(data["results"]), 13)
        self.assertEqual(next(r for r in data["results"] if r["measure"] == "Lead")["sites_exceeding"], 0)
        self.assertEqual(data["results"][0]["limit"], "<1 in 100 mL of sample")
        _, data = ask(REPLIES, "thresholds", "--kind", "aesthetic", "--measure", "manganese")
        self.assertEqual((data["results"][0]["sites_exceeding"], data["results"][0]["limit"]), (367, "0.04"))

    def test_nitrate_trends_add_up(self):
        _, data = ask(REPLIES, "trends", "--measure", "nitrate")
        self.assertEqual(sum(r["sites"] for r in data["results"]), 512)
        self.assertEqual(data["meta"]["warnings"], [])
        _, data = ask(REPLIES, "trends", "--measure", "nitrate", "--direction", "increasing")
        self.assertEqual([r["sites"] for r in data["results"]], [198, 47])

    def test_nitrate_reference_range_comes_from_the_text(self):
        _, data = ask(REPLIES, "reference-ranges", "--measure", "nitrate")
        [row] = data["results"]
        self.assertEqual((row["sites_outside"], row["sites_assessed"], row["percent_outside"], row["percent_above"]), (431, 1009, 42.7, None))
        self.assertEqual(len(ask(REPLIES, "reference-ranges")[1]["results"]), 15)

    def test_spellings_of_one_measure(self):
        for name in ("phosphorus", "phosphorous", "DRP"):
            self.assertEqual(len(ask(REPLIES, "reference-ranges", "--measure", name)[1]["results"]), 1, name)
            self.assertEqual(len(ask(REPLIES, "trends", "--measure", name)[1]["results"]), 5, name)

    def test_rates(self):
        _, data = ask(REPLIES, "rates", "--measure", "nitrate")
        self.assertEqual((data["results"][0]["median"], data["results"][0]["max"]), (0.11, 6.41))

    def test_measure_absent_from_a_table_is_an_error(self):
        code, data = ask(REPLIES, "trends", "--measure", "E. coli")
        self.assertEqual(code, 2)
        self.assertIn("this table has no measure", data["error"]["message"])

    def test_one_odd_label_is_skipped_and_counted(self):
        raw = json.loads(fixture("page.json"))
        chart = next(b for b in raw["PageBlocks"] if "g1" in b["Title"])
        chart["SeriesData"][0]["GraphCsvData"] = chart["SeriesData"][0]["GraphCsvData"].replace("Copper (0 of 644)", "Copper")
        code, data = ask({**REPLIES, PAGE: page(raw)}, "thresholds")
        self.assertEqual((code, len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 12, 1, False))

    def test_odd_and_missing_trend_rows_are_reported(self):
        body = fixture("trends.csv").replace(b"Nitrate,Indeterminate,65", b"Nitrate,Indeterminate,n/a")
        code, data = ask({**REPLIES, TRENDS: body}, "trends", "--measure", "nitrate")
        self.assertEqual((code, len(data["results"]), data["meta"]["skipped_records"]), (0, 4, 1))
        self.assertIn("do not add up", data["meta"]["warnings"][0])

    def test_newest_edition_and_second_list_page(self):
        newest = json.loads(fixture("list.json"))
        newest["PaginatedBlockPages"].append({"Title": "Groundwater quality: Data to 2026", "PageLink": "/indicators/new/", "PageDate": "2027-04-01 10:45:00"})
        raw = json.loads(fixture("page.json"))
        raw["Title"] = "Groundwater quality: Data to 2026"
        new = "https://www.stats.govt.nz/indicators/new/"
        _, data = ask({**REPLIES, LIST: page(newest), new: page(raw)}, "rates")
        self.assertEqual(data["meta"]["source_url"], new)
        other = json.loads(fixture("list.json"))
        other["PaginatedBlockPages"] = [e for e in other["PaginatedBlockPages"] if "Ground" not in e["Title"]]
        self.assertEqual(ask({**REPLIES, LIST: page(other), LIST + "&start=12": REPLIES[LIST]}, "rates")[0], 0)

    def test_missing_chart_is_an_error(self):
        raw = json.loads(fixture("page.json"))
        raw["PageBlocks"] = [b for b in raw["PageBlocks"] if "g1" not in b["Title"]]
        self.assertEqual(ask({**REPLIES, PAGE: page(raw)}, "thresholds")[0], 6)


if __name__ == "__main__":
    unittest.main()
