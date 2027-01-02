#!/usr/bin/env python3
"""Offline tests with the whole 2024 irrigation table and the 2022 indicator charts."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture, text, workbook_fixture

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=4"
HOME = "https://www.stats.govt.nz/information-releases/agricultural-production-statistics-year-to-june-"
FILES = "https://www.stats.govt.nz/assets/Uploads/Agricultural-production-statistics/Agricultural-production-statistics-Year-to-June-"
BOOK25 = FILES + "2025/Download-data/agricultural-production-statistics-year-to-june-2025.xlsx"
BOOK24 = FILES + "2024-final/Download-data/agricultural-production-statistics-year-to-june-2024-final.xlsx"
INDICATORS = "https://www.stats.govt.nz/indicators/?categoryFiltersID=1625&topicFiltersID=1906"
INDICATOR = "https://www.stats.govt.nz/indicators/irrigated-land-data-to-2022/"
REPLIES = {LIST: page_fixture("releases.json"), HOME + "2025/": page_fixture("aps-2025.json"), HOME + "2024-final/": page_fixture("aps-2024.json"),
           BOOK25: workbook_fixture("workbook-2025.json"), BOOK24: workbook_fixture("workbook-2024.json"),
           INDICATORS: page_fixture("indicators.json"), INDICATOR: page_fixture("indicator.json")}


def with_change(change):
    return {**REPLIES, BOOK24: workbook_fixture("workbook-2024.json", change)}


def row_of(sheets, label):
    return next(r for r in sheets["Table 13"].values() if r.get("A") == label)


class Irrigation(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("region", "--name", "Canterbury")

    def test_incomplete_latest_release_cannot_select_an_older_one(self):
        import json
        from offline_support import fixture, page
        raw = json.loads(fixture("releases.json"))
        for key in ("PageLink", "PageDate"):
            listing = dict(raw)
            first = next(r for r in raw["PaginatedBlockPages"] if "/information-releases/" in r["PageLink"])
            listing["PaginatedBlockPages"] = [{**first, key: ""}, *raw["PaginatedBlockPages"]]
            self.assertEqual(self.fail_with(page(listing))[0], 6, key)

    def test_newest_indicator_without_link_cannot_be_ignored(self):
        newest = json.loads(fixture("indicators.json"))
        newest["PaginatedBlockPages"].insert(0, {"Title": "Irrigated land: Data to 2026"})
        self.assertEqual(ask({**REPLIES, INDICATORS: page(newest)}, "history", "--by", "system")[0], 6)

    def test_missing_system_year_cannot_look_complete(self):
        def change(sheets):
            del sheets["Table 13"]["7"]["D"]
        self.assertEqual(ask(with_change(change), *self.ARGS, "--year", "2024")[0], 6)

    def test_canterbury(self):
        _, data = ask(REPLIES, *self.ARGS)
        rows = {r["system"]: r for r in data["results"]}
        self.assertEqual(([a["hectares"] for a in rows["total"]["areas"]], rows["total"]["published_change_percent"]), ([479900, 488000], 1.7))
        self.assertEqual([a["hectares"] for a in rows["spray"]["areas"]], [459200, 457500])
        self.assertEqual(rows["micro"]["areas"][1], {"year": 2024, "hectares": None, "marker": "S", "marker_meaning": "suppressed"})
        self.assertIsNone(rows["micro"]["published_change_percent"])
        self.assertEqual(data["meta"]["suppressed_figures"], 2)

    def test_newer_release_without_the_table_is_named_and_not_called_overdue(self):
        _, data = ask(REPLIES, *self.ARGS)
        self.assertEqual(data["meta"]["newer_releases_without_irrigation"], ["Agricultural production statistics: Year to June 2025"])
        self.assertFalse(any("out of date" in w for w in data["meta"]["warnings"]))
        self.assertIn("12 May 2025", data["meta"]["revision_note"])

    def test_all_regions_and_dash(self):
        _, data = ask(REPLIES, "region", "--system", "total", "--year", "2024")
        self.assertEqual(len(data["results"]), 20)
        rows = {r["region"]: r["areas"][0] for r in data["results"]}
        self.assertEqual((rows["New Zealand"]["hectares"], rows["Waikato"]["marker"]), (798600, "S"))
        self.assertEqual((rows["Chatham Islands"]["hectares"], rows["Chatham Islands"]["marker_meaning"]), (None, "nil or zero, as published"))
        self.assertIn("suppressed", text(REPLIES, "region", "--name", "Waikato", "--system", "total"))

    def test_names_without_marks(self):
        for name, region in (("hawkes bay", "Hawke's Bay"), ("Manawatu-Whanganui", "Manawatū-Whanganui"), ("new zealand", "New Zealand")):
            self.assertEqual({r["region"] for r in ask(REPLIES, "region", "--name", name)[1]["results"]}, {region})

    def test_history(self):
        _, data = ask(REPLIES, "history", "--by", "region", "--name", "Otago")
        self.assertEqual([(r["year"], r["hectares"]) for r in data["results"]], [(2002, 60666.7), (2017, 94151.8), (2022, 101970.2)])
        _, data = ask(REPLIES, "history", "--by", "land-use", "--name", "dairy", "--year", "2022")
        self.assertEqual([r["hectares"] for r in data["results"]], [443402.2])
        _, data = ask(REPLIES, "history", "--by", "region", "--name", "Chatham", "--year", "2022")
        self.assertEqual([r["hectares"] for r in data["results"]], [0])

    def test_input_errors(self):
        for args in (["region", "--name", "Queenstown"], ["region", "--year", "2017"], ["region", "--system", "pivot"], ["history"],
                     ["history", "--by", "system", "--year", "2002"], ["history", "--by", "farm-type", "--name", "llama"]):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)

    def test_odd_cell_is_named(self):
        def change(sheets):
            row_of(sheets, "Canterbury")["D"] = "488k"
        _, data = ask(with_change(change), *self.ARGS)
        self.assertEqual((data["results"][0]["areas"][1]["hectares"], data["meta"]["skipped_records"], data["meta"]["complete"]), (None, 1, False))

    def test_changed_table_and_no_table(self):
        def short(sheets):
            for key in [k for k, r in sheets["Table 13"].items() if r.get("A") in ("Otago", "Southland", "Tasman")]:
                del sheets["Table 13"][key]
        self.assertEqual(ask(with_change(short), *self.ARGS)[0], 6)
        only = json.loads(fixture("releases.json"))
        only["PaginatedBlockPages"] = [e for e in only["PaginatedBlockPages"] if "2025" in e["Title"]]
        self.assertEqual(ask({**REPLIES, LIST: page(only)}, *self.ARGS)[0], 6)


if __name__ == "__main__":
    unittest.main()
