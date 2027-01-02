#!/usr/bin/env python3
"""Offline tests with five start years from the February 2026 workbook."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture, workbook_fixture

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=89"
PAGE = "https://www.stats.govt.nz/information-releases/new-zealand-business-demography-statistics-at-february-2026/"
BOOK = ("https://www.stats.govt.nz/assets/Uploads/New-Zealand-business-demography-statistics/New-Zealand-business-demography-statistics-At-February-2026/"
        "Download-data/new-zealand-business-demography-statistics-at-february-2026.xlsx")
REPLIES = {LIST: page_fixture("list.json"), PAGE: page_fixture("page.json"), BOOK: workbook_fixture("workbook.json")}


def with_change(change):
    return {**REPLIES, BOOK: workbook_fixture("workbook.json", change)}


def row_of(sheet, born, label):
    """The cells of one row, found by its block and label."""
    inside = False
    for cells in sheet.values():
        inside = cells.get("A") == f"Enterprise births in {born}" or (inside and not str(cells.get("A", "")).startswith("Enterprise births"))
        if inside and str(cells.get("A")) == label:
            return cells
    raise AssertionError(label)


class Survival(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("industry", "--name", "construction", "--started", "2021")

    def test_incomplete_latest_release_cannot_select_an_older_one(self):
        import json
        from offline_support import page
        raw = json.loads(fixture("list.json"))
        for key in ("PageLink", "PageDate"):
            listing = dict(raw)
            first = raw["PaginatedBlockPages"][0]
            listing["PaginatedBlockPages"] = [{**first, key: ""}, *raw["PaginatedBlockPages"]]
            self.assertEqual(self.fail_with(page(listing))[0], 6, key)

    def test_employee_group_is_not_a_prefix(self):
        self.assertEqual(ask(REPLIES, "size", "--employees", "1")[0], 2)

    def test_duplicate_reference_year_is_not_two_survival_rates(self):
        def change(sheets):
            header = next(row for row in sheets["Table 11"].values() if row.get("K") == 2026)
            header["K"] = 2025
        self.assertEqual(ask(with_change(change), *self.ARGS)[0], 6)

    def test_published_curves(self):
        _, data = ask(REPLIES, "industry", "--name", "construction", "--started", "2021")
        self.assertEqual([(r["year"], r["percent"]) for r in data["results"]], [(2022, 87), (2023, 73), (2024, 61), (2025, 53), (2026, 45)])
        _, data = ask(REPLIES, "industry", "--name", "accommodation and food", "--started", "2021", "--year", "2026")
        self.assertEqual([(r["percent"], r["years_after"], r["provisional"]) for r in data["results"]], [(44, 5, True)])
        self.assertIn("October 2027", data["meta"]["release"]["next_release"])

    def test_sizes(self):
        for asked, label, percent in (("1-5", "1–5", 41), ("0", "0", 25), ("100+", "100 +", 80), ("all", "All size groups", 28)):
            _, data = ask(REPLIES, "size", "--employees", asked, "--started", "2016", "--year", "2026")
            self.assertEqual([(r["size"], r["percent"]) for r in data["results"]], [(label, percent)], asked)

    def test_numeric_zero_label(self):
        _, data = ask(REPLIES, "size", "--employees", "0", "--started", "2024")
        self.assertEqual([r["percent"] for r in data["results"]], [84, 66])

    def test_unknown_values_are_errors(self):
        for args in (["industry", "--name", "cafes"], ["industry", "--started", "2015"], ["industry", "--year", "2030"], ["size", "--employees", "12"],
                     ["industry", "--started", "2021", "--year", "2020"], ["industry", "--limit", "0"]):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)

    def test_limit_is_marked(self):
        _, data = ask(REPLIES, "industry", "--limit", "3")
        self.assertEqual((len(data["results"]), data["meta"]["complete"]), (3, False))
        self.assertGreater(data["meta"]["rows_found"], 3)

    def test_marker_is_kept_and_not_a_zero(self):
        def change(sheets):
            row_of(sheets["Table 11"], 2021, "E Construction")["K"] = "S"
        _, data = ask(with_change(change), *self.ARGS)
        self.assertEqual((data["results"][-1]["percent"], data["results"][-1]["marker"]), (None, "S"))

    def test_odd_value_and_missing_row_are_named(self):
        def change(sheets):
            row_of(sheets["Table 11"], 2021, "E Construction")["K"] = 450
            row_of(sheets["Table 11"], 2018, "B Mining").clear()
        code, data = ask(with_change(change), *self.ARGS)
        self.assertEqual((code, len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 4, 2, False))
        self.assertIn("B Mining, births in 2018: no row", data["meta"]["warnings"][0])

    def test_tables_are_found_by_title(self):
        def renumber(sheets):
            sheets["Table 14"] = sheets.pop("Table 11")
        self.assertEqual(ask(with_change(renumber), *self.ARGS)[0], 0)

        def remove(sheets):
            del sheets["Table 11"]
        self.assertEqual(ask(with_change(remove), *self.ARGS)[0], 6)

    def test_overdue_edition_warns(self):
        raw = json.loads(fixture("page.json"))
        raw["PageBlocks"][-1]["Content"] = raw["PageBlocks"][-1]["Content"].replace("2027", "2025")
        _, data = ask({**REPLIES, PAGE: page(raw)}, *self.ARGS)
        self.assertIn("may be out of date", data["meta"]["warnings"][0])

    def test_groups(self):
        _, data = ask(REPLIES, "groups")
        self.assertEqual([r["command"] for r in data["results"]], ["industry", "size"])
        self.assertEqual(data["results"][1]["groups"][0], "0")


if __name__ == "__main__":
    unittest.main()
