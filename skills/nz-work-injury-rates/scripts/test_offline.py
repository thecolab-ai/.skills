#!/usr/bin/env python3
"""Offline tests with selected rows of the 2002-2025 trends tables."""
import unittest

from offline_support import SourceFaults, ask, page_fixture, text, workbook_fixture

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=63"
PAGE = "https://www.stats.govt.nz/information-releases/injury-statistics-work-related-claims-2025/"
BOOK = ("https://www.stats.govt.nz/assets/Uploads/Injury-statistics-work-related-claims/Injury-statistics-work-related-claims-2025/Download-data/"
        "injury-statistics-work-related-claims-2025-trends-tables-for-2002-2025.xlsx")
REPLIES = {LIST: page_fixture("list.json"), PAGE: page_fixture("page.json"), BOOK: workbook_fixture("workbook.json")}


def with_change(change):
    return {**REPLIES, BOOK: workbook_fixture("workbook.json", change)}


def row_of(sheet, label):
    return next(cells for cells in sheet.values() if label in (cells.get("A"), cells.get("B"), cells.get("C")))


class Injuries(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("rates", "--by", "industry", "--name", "construction")

    def pairs(self, *args):
        code, data = ask(REPLIES, *args)
        self.assertEqual(code, 0, data)
        return [(r["year"], r["value"]) for r in data["results"]], data

    def test_incomplete_latest_release_cannot_select_an_older_one(self):
        import json
        from offline_support import fixture, page
        raw = json.loads(fixture("list.json"))
        for key in ("PageLink", "PageDate"):
            listing = dict(raw)
            first = next(r for r in raw["PaginatedBlockPages"] if "/information-releases/" in r["PageLink"])
            listing["PaginatedBlockPages"] = [{**first, key: ""}, *raw["PaginatedBlockPages"]]
            self.assertEqual(self.fail_with(page(listing))[0], 6, key)

    def test_damaged_year_header_must_not_shift_the_latest_year(self):
        for label in ("2024", "2025 provisional?"):
            def change(sheets):
                sheets["Table 4"]["8"]["AA"] = label
            self.assertEqual(ask(with_change(change), *self.ARGS)[0], 6, label)

    def test_construction_and_total(self):
        got, data = self.pairs(*self.ARGS)
        self.assertEqual((len(got), got[:2]), (5, [(2025, 106), (2024, 113)]))
        self.assertEqual([r["provisional"] for r in data["results"]], [True, False, False, False, False])
        self.assertEqual(self.pairs("rates", "--by", "total", "--from", "2024")[0], [(2025, 78), (2024, 82)])
        self.assertEqual(self.pairs("rates", "--by", "region", "--name", "Wellington", "--year", "2025")[0], [(2025, 52)])

    def test_break_in_2016_is_said_only_when_crossed(self):
        self.assertIn("2016", self.pairs("rates", "--by", "total", "--from", "2015")[1]["meta"]["warnings"][0])
        self.assertEqual(self.pairs("rates", "--by", "total", "--from", "2016")[1]["meta"]["warnings"], [])
        self.assertEqual(self.pairs("claims", "--by", "total", "--from", "2015")[1]["meta"]["warnings"], [])

    def test_unavailable_years_are_null(self):
        got, data = self.pairs("rates", "--by", "industry", "--name", "mining", "--year", "2008")
        self.assertEqual((got, data["results"][0]["marker"]), ([(2008, None)], ".."))
        self.assertIn("not available", text(REPLIES, "rates", "--by", "industry", "--name", "mining", "--year", "2008"))

    def test_claims_units_parts_and_real_zero(self):
        got, data = self.pairs("claims", "--by", "industry", "--name", "construction", "--year", "2025")
        self.assertEqual((got, data["results"][0]["unit"]), ([(2025, 29.3)], "thousand claims"))
        _, data = self.pairs("claims", "--by", "industry", "--name", "forestry", "--year", "2025")
        self.assertEqual([(r["name"], r.get("part_of")) for r in data["results"]], [("Forestry", "Agriculture, forestry, and fishing")])
        _, data = self.pairs("claims", "--by", "injury", "--name", "burns", "--year", "2025")
        self.assertEqual((data["results"][0]["value"], data["results"][0]["part_of"]), (2.5, "Injury, poisoning, and consequences of external causes"))
        self.assertEqual(self.pairs("claims", "--by", "employment", "--name", "other", "--year", "2025")[0], [(2025, 0)])

    def test_summary(self):
        _, data = self.pairs("summary", "--year", "2025")
        rows = {r["measure"]: (r["value"], r["unit"]) for r in data["results"]}
        self.assertEqual(rows["Number of claims"], (201, "thousand"))
        self.assertEqual(rows["Number of fatal claims"], (57, "claims"))
        self.assertEqual(rows["Entitlement claims as a percentage of all claims"], (22, "percent"))
        self.assertEqual(len(rows), 7)

    def test_input_errors(self):
        for args in (["rates", "--by", "occupation"], ["rates", "--by", "industry", "--name", "plumbing"], ["rates", "--by", "age", "--year", "1999"],
                     ["rates"], ["summary", "--year", "2025", "--from", "2020"], ["rates", "--by", "company"]):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)

    def test_odd_value_is_skipped_and_named(self):
        def change(sheets):
            row_of(sheets["Table 4"], "Construction")["AA"] = "106?"
        _, data = ask(with_change(change), *self.ARGS)
        self.assertEqual((len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (4, 1, False))

    def test_missing_table_and_section(self):
        def table(sheets):
            del sheets["Table 4"]
        self.assertEqual(ask(with_change(table), *self.ARGS)[0], 6)

        def section(sheets):
            row_of(sheets["Table 4"], "Industry(7)")["A"] = "Sector"
        self.assertEqual(ask(with_change(section), *self.ARGS)[0], 6)


if __name__ == "__main__":
    unittest.main()
