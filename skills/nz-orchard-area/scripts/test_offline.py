#!/usr/bin/env python3
"""Offline tests with 14 crops of the 2022 farm census and both crop tables of the 2024 survey."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture, text, workbook_fixture

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=4"
HOME = "https://www.stats.govt.nz/information-releases/agricultural-production-statistics-year-to-june-"
FILES = "https://www.stats.govt.nz/assets/Uploads/Agricultural-production-statistics/Agricultural-production-statistics-Year-to-June-"
NAME = "/Download-data/agricultural-production-statistics-year-to-june-"
CENSUS = FILES + "2022-final" + NAME + "2022-final-results-by-regional-territorial-authority-and-farm-type-revised.xlsx"
SURVEY = FILES + "2024-final" + NAME + "2024-final.xlsx"
REPLIES = {LIST: page_fixture("releases.json"), HOME + "2022-final/": page_fixture("aps-2022.json"), HOME + "2024-final/": page_fixture("aps-2024.json"),
           HOME + "2025/": page_fixture("aps-2025.json"), CENSUS: workbook_fixture("census-2022.json"), SURVEY: workbook_fixture("workbook-2024.json"),
           FILES + "2025" + NAME + "2025.xlsx": workbook_fixture("workbook-2025.json")}


def with_census(change):
    return {**REPLIES, CENSUS: workbook_fixture("census-2022.json", change)}


def row_of(sheets, place, sheet="Table 2"):
    return next(r for r in sheets[sheet].values() if r.get("A") == place)


class Orchards(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("census", "--crop", "apples", "--place", "Hastings")

    def test_incomplete_latest_release_cannot_select_an_older_one(self):
        import json
        from offline_support import fixture, page
        raw = json.loads(fixture("releases.json"))
        for key in ("PageLink", "PageDate"):
            listing = dict(raw)
            first = next(r for r in raw["PaginatedBlockPages"] if "/information-releases/" in r["PageLink"])
            listing["PaginatedBlockPages"] = [{**first, key: ""}, *raw["PaginatedBlockPages"]]
            self.assertEqual(ask({**REPLIES, LIST: page(listing)}, "recent")[0], 6, key)

    def test_missing_district_crop_is_not_an_empty_answer(self):
        def change(sheets):
            del sheets["Table 2"]["4"]["FH"]
        code, data = ask(with_census(change), "census", "--place", "Hastings", "--crop", "avocados")
        self.assertEqual(code, 6)

    def test_missing_recent_table_is_not_a_complete_survey(self):
        def change(sheets):
            del sheets["Table 10"]
        book = workbook_fixture("workbook-2024.json", change)
        _, data = ask({**REPLIES, SURVEY: book}, "recent")
        self.assertFalse(data["meta"]["complete"])
        self.assertTrue(data["results"])

    def test_hastings_apples(self):
        _, data = ask(REPLIES, *self.ARGS)
        self.assertEqual(data["results"], [{"place": "Hastings District", "level": "district", "crop": "Apples (planted area)", "line_code": "lc8500",
                                            "unit": "hectares", "area": 4977}])
        self.assertEqual(data["meta"]["latest_data"], "June 2022")
        self.assertTrue(any("Cyclone Gabrielle" in n for n in data["meta"]["notes"]))
        self.assertTrue(data["meta"]["complete"])

    def test_kiwifruit_types(self):
        _, data = ask(REPLIES, "census", "--crop", "kiwifruit", "--place", "Western Bay of Plenty")
        self.assertEqual([r["area"] for r in data["results"]], [3997, 3936, 130, 8063])
        self.assertTrue(all("canopy area" in r["crop"] for r in data["results"]))

    def test_place_that_is_a_region_and_a_district(self):
        _, data = ask(REPLIES, "census", "--crop", "apples", "--place", "gisborne")
        self.assertEqual([(r["place"], r["level"], r["area"]) for r in data["results"]], [("Gisborne Region", "region", 625), ("Gisborne District", "district", 625)])
        _, data = ask(REPLIES, "census", "--crop", "apples", "--place", "gisborne", "--level", "district")
        self.assertEqual(len(data["results"]), 1)
        self.assertEqual([r["place"] for r in ask(REPLIES, "census", "--crop", "apples", "--place", "hawkes bay")[1]["results"]], ["Hawke's Bay Region"])
        self.assertEqual([(r["level"], r["area"]) for r in ask(REPLIES, "census", "--crop", "apples", "--place", "NZ")[1]["results"]], [("country", 9811)])

    def test_largest_first_with_suppressed_named(self):
        _, data = ask(REPLIES, "census", "--crop", "wine grapes")
        places = [r for r in data["results"] if r["level"] == "district"]
        self.assertEqual([r["place"] for r in places[:2]], ["Marlborough District", "Hastings District"])
        self.assertEqual((len(data["results"]), len(places)), (70, 67))
        self.assertEqual(places[-1]["marker"], "S")
        self.assertEqual(len(data["meta"]["suppressed_places"]), data["meta"]["suppressed_figures"])
        self.assertIn("null, not zero", data["meta"]["warnings"][0])

    def test_limit_is_partial(self):
        _, data = ask(REPLIES, "census", "--crop", "avocados", "--level", "region", "--limit", "4")
        self.assertEqual((len(data["results"]), data["meta"]["rows_found"], data["meta"]["complete"]), (4, 20, False))
        self.assertEqual(data["results"][-1]["place"], "Northland Region")

    def test_groups_and_units(self):
        units = {g: {r["unit"] for r in ask(REPLIES, "census", "--place", "Hastings", "--group", g)[1]["results"]} for g in ("fruit", "vegetables", "flowers", "indoor")}
        self.assertEqual(units, {"fruit": {"hectares"}, "vegetables": {"hectares"}, "flowers": {"hectares"}, "indoor": {"square metres"}})
        _, data = ask(REPLIES, "census", "--place", "Hastings")
        self.assertEqual(len(data["results"]), 8)
        self.assertFalse(any("drilled" in r["crop"] for r in data["results"]))

    def test_recent(self):
        _, data = ask(REPLIES, "recent", "--crop", "kiwifruit", "--region", "bay of plenty")
        self.assertEqual({r["region"]: [a["area"] for a in r["areas"]] for r in data["results"]}, {"Bay of Plenty": [11250, 10890]})
        self.assertEqual((data["results"][0]["published_change_percent"], data["meta"]["latest_data"]), (-3.3, "June 2024"))
        self.assertEqual(data["meta"]["newer_releases_without_crops"], ["Agricultural production statistics: Year to June 2025"])
        _, data = ask(REPLIES, "recent", "--region", "marlborough")
        rows = {r["crop"]: r for r in data["results"]}
        self.assertEqual(len(rows), 11)
        self.assertEqual(([a["area"] for a in rows["Wine grapes"]["areas"]], rows["Avocados"]["areas"][0]["marker"]), ([23480, 26230], "S"))
        self.assertIn("nil or zero", text(REPLIES, "recent", "--region", "marlborough"))
        self.assertEqual(len(ask(REPLIES, "recent")[1]["results"]), 220)

    def test_census_release_on_a_later_page(self):
        def only(keep):
            data = json.loads(fixture("releases.json"))
            data["PaginatedBlockPages"] = [e for e in data["PaginatedBlockPages"] if ("2022 (final)" in e["Title"]) == keep]
            return page(data)
        self.assertEqual(ask({**REPLIES, LIST: only(False), LIST + "&start=12": only(True)}, *self.ARGS)[0], 0)

    def test_odd_cell_is_skipped_and_named(self):
        def change(sheets):
            column = next(c for c, v in sheets["Table 2"]["4"].items() if v == "lc8500")
            row_of(sheets, "Napier City")[column] = "x"
        code, data = ask(with_census(change), "census", "--crop", "apples")
        self.assertEqual((code, len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 69, 1, False))
        self.assertIn("Napier City: x", data["meta"]["warnings"][-1])

    def test_changed_tables_are_errors(self):
        def headings(sheets):
            sheets["Table 2"]["4"]["A"] = "Code"

        def unit(sheets):
            column = next(c for c, v in sheets["Table 2"]["4"].items() if v == "lc8500")
            sheets["Table 2"]["6"][column] = "Acres"

        def short(sheets):
            for key in list(sheets["Table 2"])[30:50]:
                del sheets["Table 2"][key]
        for change in (headings, unit, short):
            self.assertEqual(ask(with_census(change), *self.ARGS)[0], 6, change.__name__)

        def years(sheets):
            sheets["Table 9"]["8"]["C"] = "(Tonnes)"
        self.assertEqual(ask({**REPLIES, SURVEY: workbook_fixture("workbook-2024.json", years)}, "recent")[0], 6)

    def test_input_errors(self):
        for args in (["census"], ["census", "--crop", "bananas"], ["census", "--crop", "apples", "--place", "Bombay"], ["census", "--place", "?"],
                     ["census", "--place", "Hastings", "--level", "region"], ["census", "--crop", "apples", "--limit", "0"], ["recent", "--crop", "feijoas"],
                     ["recent", "--region", "Hastings"]):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
