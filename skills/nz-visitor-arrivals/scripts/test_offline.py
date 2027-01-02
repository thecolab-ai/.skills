#!/usr/bin/env python3
"""Offline tests with tables from the October 2026 workbook. The August edition is the same data relabelled."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture, text, workbook, workbook_fixture

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=379"
HOME = "https://www.stats.govt.nz/information-releases/international-travel-"
FILES = "https://www.stats.govt.nz/assets/Uploads/International-travel/International-travel-{0}-2026/Download-data/international-visitor-arrivals-to-new-zealand-{1}-2026.xlsx"
BOOK = FILES.format("October", "october")
RAW = fixture("workbook.json").decode()
REPLIES = {LIST: page_fixture("releases.json"), HOME + "october-2026/": page_fixture("release.json"), BOOK: workbook_fixture("workbook.json"),
           HOME + "august-2026/": page(json.loads(fixture("release.json").decode().replace("October", "August").replace("october", "august"))),
           FILES.format("August", "august"): workbook(json.loads(RAW.replace("October", "August")))}


def with_change(change):
    return {**REPLIES, BOOK: workbook_fixture("workbook.json", change)}


def newest(data):
    return {r["item"]: r["values"][-1]["value"] for r in data["results"]}


class Arrivals(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("profile", "--from", "New South Wales")

    def test_missing_latest_link_never_falls_back_to_august(self):
        raw = json.loads(fixture("releases.json"))
        raw["PaginatedBlockPages"] = [r for r in raw["PaginatedBlockPages"] if "September" not in r["Title"]]
        del raw["PaginatedBlockPages"][0]["PageLink"]
        self.assertEqual(self.fail_with(page(raw))[0], 6)

    def test_annual_heading_must_match_edition(self):
        def change(sheets):
            sheets["Tables 1&2"]["29"]["A"] = "Year ended September"
        self.assertEqual(ask(with_change(change), "total", "--by", "year")[0], 6)

    def test_duplicate_month_cannot_replace_january(self):
        def change(sheets):
            sheets["Tables 1&2"]["11"]["A"] = "Feb"
        self.assertEqual(ask(with_change(change), "total")[0], 6)

    def test_new_south_wales(self):
        _, data = ask(REPLIES, *self.ARGS)
        got = newest(data)
        self.assertEqual((got["Total visitor arrivals"], got["Holiday"], got["Auckland airport"], got["Queenstown airport"], got["Median"]),
                         (44736, 22868, 21687, 11650, 6.01))
        units = {r["item"]: r["unit"] for r in data["results"]}
        self.assertEqual((units["Median"], units["Holiday"]), ("days", "arrivals"))
        self.assertEqual((data["meta"]["visitors_from"], data["meta"]["table"], data["meta"]["latest_data"]), ("New South Wales", "Table 11", "October 2026"))

    def test_only_state_figures_are_called_a_sample(self):
        sampled = {place: any("sample" in n for n in ask(REPLIES, "profile", "--detail", "age", *(["--from", place] if place else []))[1]["meta"]["notes"])
                   for place in ("nsw", "china", "uk", "")}
        self.assertEqual(sampled, {"nsw": True, "china": False, "uk": False, "": False})

    def test_month_and_year_ended_are_kept_apart(self):
        month = ask(REPLIES, "origins", "--within", "australia")[1]["results"]
        year = ask(REPLIES, "origins", "--within", "australia", "--period", "year")[1]["results"]
        self.assertEqual((month[1]["period"], month[1]["values"][-1]["value"]), ("October month", 44736))
        self.assertEqual((year[1]["period"], year[1]["values"][-1]["value"]), ("Year ended October", 528285))

    def test_countries_and_short_names(self):
        for name, item, value in (("Australia", "Australia", 132385), ("china", "China, People's Republic of", 24055), ("USA", "United States of America", 25076),
                                  ("south korea", "Korea, Republic of", 4516), ("hong kong", "Hong Kong (SAR)", 3011), ("Oceania", "Oceania", 147658)):
            self.assertEqual(newest(ask(REPLIES, "origins", "--name", name)[1]), {item: value})

    def test_country_outside_the_table_is_not_zero(self):
        code, data = ask(REPLIES, "origins", "--name", "Brazil")
        self.assertEqual(code, 2)
        self.assertIn("small ones are not listed", data["error"]["message"])

    def test_named_month_uses_that_edition(self):
        _, data = ask(REPLIES, *self.ARGS, "--month", "2025-08", "--detail", "port", "--name", "queenstown")
        [row] = data["results"]
        self.assertEqual((row["values"], row["period"]), ([{"year": 2025, "value": 10264}], "August month"))
        self.assertNotIn("published_change", row)
        self.assertFalse(data["meta"]["warnings"])
        for month in ("2026-11", "2015-10", "2026-13", "October"):
            self.assertEqual(ask(REPLIES, *self.ARGS, "--month", month)[0], 2, month)

    def test_month_missing_from_the_first_page_is_looked_for(self):
        older = json.loads(fixture("releases.json"))
        older["PaginatedBlockPages"] = [e for e in older["PaginatedBlockPages"] if "August" in e["Title"]]
        first = json.loads(fixture("releases.json"))
        first["PaginatedBlockPages"] = [e for e in first["PaginatedBlockPages"] if "August" not in e["Title"]]
        replies = {**REPLIES, LIST: page(first), LIST + "&start=12": page(older)}
        self.assertEqual(ask(replies, *self.ARGS, "--month", "2026-08")[0], 0)

    def test_totals(self):
        _, data = ask(REPLIES, "total", "--by", "month")
        rows = {r["period"]: r["arrivals"] for r in data["results"]}
        self.assertEqual((len(rows), rows["2025-12"], rows["2026-01"], rows["2026-10"]), (60, 502640, 385426, 288329))
        _, data = ask(REPLIES, "total", "--by", "year")
        self.assertEqual(data["results"][-1], {"period": "Year ended October 2026", "arrivals": 3763085, "published_change_percent": 9.1})
        self.assertIn("Year ended October 2021: 206,412 (-89.1%)", text(REPLIES, "total", "--by", "year"))

    def test_calendar_year_columns(self):
        def change(sheets):
            for column, year in zip("BCDEF", range(2022, 2027)):
                sheets["Tables 1&2"]["6"][column] = str(year)
        rows = ask(with_change(change), "total")[1]["results"]
        self.assertEqual((rows[0]["period"], rows[-1]["period"]), ("2022-11", "2026-10"))

    def test_odd_cell_is_skipped_and_named(self):
        def change(sheets):
            sheets["Table 11"]["12"]["G"] = "n/a"
        code, data = ask(with_change(change), *self.ARGS)
        self.assertEqual((code, data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 1, False))
        self.assertIn("Holiday, 2026", data["meta"]["warnings"][0])

    def test_changed_tables_are_errors(self):
        def moved(sheets):
            sheets["Table 11"]["3"]["A"] = "Key characteristics of visitors from Queensland"

        def lost(sheets):
            del sheets["Table 11"]["35"]

        def short(sheets):
            del sheets["Contents"], sheets["Tables 1&2"]
        for change in (moved, lost, short):
            self.assertEqual(ask(with_change(change), *self.ARGS)[0], 6, change.__name__)
        self.assertEqual(ask(with_change(short), "total")[0], 6)

    def test_input_errors(self):
        for args in (["origins", "--within", "France"], ["profile", "--from", "Wellington"], ["profile", "--detail", "gender"], ["profile", "--name", "Napier"],
                     ["profile", "--from", "?"]):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
