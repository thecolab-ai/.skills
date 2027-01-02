#!/usr/bin/env python3
"""Offline tests with the September 2024 edition's small CSV files and key findings."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture

LIST = "https://www.stats.govt.nz/indicators/?categoryFiltersID=1625&topicFiltersID=1899"
NO2 = "https://www.stats.govt.nz/indicators/nitrogen-dioxide-concentrations-data-to-2023/"
CO = "https://www.stats.govt.nz/indicators/carbon-monoxide-concentrations-data-to-2023/"
FILES = "https://www.stats.govt.nz/assets/Uploads/Environment-indicators-2024/"
HOURS = FILES + "Nitrogen-dioxide-concentrations-Data-to-2023/CSVs/no2-hourly-exceedances-NESAQ-standards-2020-2023.csv"
DAYS = FILES + "Nitrogen-dioxide-concentrations-Data-to-2023/CSVs/NO2-days-above-WHO-guideline-2020-2023.csv"
TREND = FILES + "Nitrogen-dioxide-concentrations-Data-to-2023/CSVs/no2-trends-2016-2023.csv"
CO_TREND = FILES + "Carbon-monoxide-concentrations-Data-to-2023/Graph-CSVs/co-annual-trends-2016-2023.csv"
REPLIES = {LIST: page_fixture("list.json"), NO2: page_fixture("no2.json"), CO: page_fixture("co.json"), HOURS: fixture("hours.csv"),
           DAYS: fixture("days.csv"), TREND: fixture("no2-trends.csv"), CO_TREND: fixture("co-trends.csv")}


class Air(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("exceedances", "--site", "Customs Street")

    def test_newest_indicator_without_link_cannot_be_ignored(self):
        newest = json.loads(fixture("list.json"))
        newest["PaginatedBlockPages"].insert(0, {"Title": "Nitrogen dioxide concentrations: Data to 2026"})
        self.assertEqual(ask({**REPLIES, LIST: page(newest)}, *self.ARGS)[0], 6)

    def test_bad_count_is_not_reported_as_no_published_record(self):
        body = fixture("days.csv").replace(b",117,", b",n/a,")
        _, data = ask({**REPLIES, DAYS: body}, *self.ARGS, "--year", "2023")
        self.assertNotIn("no_record", data["meta"])
        self.assertFalse(data["meta"]["complete"])

    def test_wrong_pollutant_file_is_not_a_bad_place_filter(self):
        body = fixture("no2-trends.csv").replace(b'"NO2"', b'"CO"')
        self.assertEqual(ask({**REPLIES, TREND: body}, "trends", "--pollutant", "NO2")[0], 6)

    def test_inconsistent_trend_dates_do_not_overstate_freshness(self):
        changed = REPLIES[NO2].replace(b"trends-2016-2023", b"trends-2016-2022")
        older = TREND.replace("2016-2023", "2016-2022")
        _, data = ask({**REPLIES, NO2: changed, older: REPLIES[TREND]}, "trends", "--pollutant", "NO2")
        self.assertEqual(data["meta"]["latest_data"], "2022")

    def test_customs_street_days_and_real_zero_hours(self):
        _, data = ask(REPLIES, "exceedances", "--site", "Customs Street", "--year", "2023")
        self.assertEqual([(r["count"], r["unit"], r["limit"]) for r in data["results"]], [(0, "hours", "200 µg/m³"), (117, "days", "25 µg/m³")])
        self.assertTrue(data["meta"]["complete"])

    def test_generator_explains_2022_only(self):
        _, data = ask(REPLIES, "exceedances", "--site", "Customs St", "--standard", "national")
        self.assertEqual([r["count"] for r in data["results"]], [5, 0, 94, 0])
        self.assertEqual([r["year"] for r in data["results"] if "mobile power generator" in r.get("explanation", "")], [2022])

    def test_missing_rows_are_gaps_and_not_zeros(self):
        code, data = ask(REPLIES, "exceedances", "--site", "Queen Street", "--year", "2023")
        self.assertEqual((code, data["results"], data["meta"]["complete"], len(data["meta"]["no_record"])), (0, [], False, 2))
        code, data = ask(REPLIES, "exceedances", "--site", "Glen Eden", "--standard", "who")
        self.assertEqual((code, data["results"], len(data["meta"]["no_record"])), (0, [], 4))
        self.assertIn("not a zero", data["meta"]["warnings"][0])

    def test_unknown_names_and_years(self):
        for args in (["--site", "Riccarton"], ["--council", "Otago"], ["--year", "2019"], ["--site", "Penrose", "--council", "Wellington"]):
            self.assertEqual(ask(REPLIES, "exceedances", *args)[0], 2, args)

    def test_trends_keep_units_apart(self):
        _, data = ask(REPLIES, "trends", "--pollutant", "NO2", "--site", "Queen")
        [row] = data["results"]
        self.assertEqual((row["change_per_year"], row["confidence_95"], row["unit"], row["direction"], row["period"]),
                         (-2.606, {"low": -3.755, "high": -1.557}, "µg/m³ per year", "Decreasing", "2016 to 2023"))
        _, data = ask(REPLIES, "trends", "--pollutant", "CO")
        self.assertEqual({r["unit"] for r in data["results"]}, {"mg/m³ per year"})

    def test_no_site_with_that_direction_is_a_successful_empty_answer(self):
        code, data = ask(REPLIES, "trends", "--pollutant", "NO2", "--direction", "increasing")
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], True))

    def test_findings_keep_their_lead_ins(self):
        _, data = ask(REPLIES, "findings", "--pollutant", "NO2")
        row = next(r for r in data["results"] if r["finding"] == "Penrose")
        self.assertIn("three sites were above the guideline every year", row["about"])
        self.assertFalse(any("Text alternative" in r["finding"] for r in data["results"]))
        self.assertEqual({r["section"] for r in data["results"]}, {"For regional councils and unitary authorities", "For NZ Transport Agency Waka Kotahi monitoring network"})
        _, data = ask(REPLIES, "findings", "--pollutant", "CO")
        self.assertIn("none exceeded the NESAQ", data["results"][0]["finding"])

    def test_odd_value_is_skipped_and_named(self):
        body = fixture("days.csv").replace(b",117,", b",n/a,")
        self.assertNotEqual(body, fixture("days.csv"))
        _, data = ask({**REPLIES, DAYS: body}, "exceedances", "--site", "Customs St")
        self.assertEqual((len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (7, 1, False))

    def test_cut_file_and_missing_link(self):
        self.assertEqual(ask({**REPLIES, TREND: fixture("no2-trends.csv")[:-30]}, "trends", "--pollutant", "NO2")[0], 6)
        raw = json.loads(fixture("no2.json"))
        raw["PageBlocks"][-1]["Content"] = raw["PageBlocks"][-1]["Content"].replace("no2-trends-2016-2023.csv", "x.csv")
        self.assertEqual(ask({**REPLIES, NO2: page(raw)}, "trends", "--pollutant", "NO2")[0], 6)


if __name__ == "__main__":
    unittest.main()
