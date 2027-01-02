#!/usr/bin/env python3
"""Offline tests with nine measures of the 2025 survey CSV and its whole notes file."""
import unittest

from offline_support import SourceFaults, ask, fixture, page_fixture, text

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=108"
RELEASE = "https://www.stats.govt.nz/information-releases/research-and-development-survey-2025/"
FILES = "https://www.stats.govt.nz/assets/Uploads/Research-and-development-survey/Research-and-development-survey-2025/Download-data/research-and-development-survey-2025"
SURVEY = FILES + ".csv"
REPLIES = {LIST: page_fixture("releases.json"), RELEASE: page_fixture("release.json"), SURVEY: fixture("survey.csv"), FILES + "-csv-notes.csv": fixture("notes.csv")}
SPENDING = ("figures", "--measure", "spending")


def changed(old: bytes, new: bytes):
    body = fixture("survey.csv")
    assert old in body, old
    return {**REPLIES, SURVEY: body.replace(old, new, 1)}


class Research(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, (*SPENDING, "--by", "industry", "--name", "computer")

    def test_incomplete_latest_release_cannot_select_an_older_one(self):
        import json
        from offline_support import fixture, page
        raw = json.loads(fixture("releases.json"))
        for key in ("PageLink", "PageDate"):
            listing = dict(raw)
            first = next(r for r in raw["PaginatedBlockPages"] if "/information-releases/" in r["PageLink"])
            listing["PaginatedBlockPages"] = [{**first, key: ""}, *raw["PaginatedBlockPages"]]
            self.assertEqual(self.fail_with(page(listing))[0], 6, key)

    def test_bad_year_does_not_break_answer_or_hide_skips_in_measures(self):
        replies = changed(b"12_Computer services,2025,1126", b"12_Computer services,unknown,1126")
        for args in (self.ARGS, ("measures",)):
            code, data = ask(replies, *args)
            self.assertEqual((code, data["meta"]["complete"]), (0, False))
            self.assertTrue(data["results"])

    def test_missing_cautions_are_disclosed(self):
        _, data = ask({**REPLIES, FILES + "-csv-notes.csv": b"Under maintenance"}, *self.ARGS)
        self.assertFalse(data["meta"]["complete"])
        self.assertIn("12", data["meta"]["warnings"][-1])

    def test_single_2016_year_has_the_promised_warning(self):
        _, data = ask(REPLIES, *SPENDING, "--by", "sector", "--year", "2016")
        self.assertTrue(any("2016" in w for w in data["meta"]["warnings"]))

    def test_computer_services(self):
        _, data = ask(REPLIES, *self.ARGS)
        rows = {r["year"]: r for r in data["results"]}
        self.assertEqual(list(rows), [2021, 2022, 2023, 2024, 2025])
        self.assertEqual(rows[2025], {"industry": "Computer services", "year": 2025, "value": 1126, "relative_sampling_error_percent": 10.2, "revised": False,
                                      "provisional": False})
        self.assertEqual((data["meta"]["unit"], data["meta"]["measure"], data["meta"]["measure_code"]), ("NZ Dollars (millions)", "Total R&D Expenditure", "01"))
        self.assertEqual(data["meta"]["footnotes"], {"12": "Dollar figures exclude GST and are rounded to the nearest million."})

    def test_odd_years_have_no_total(self):
        _, data = ask(REPLIES, *SPENDING, "--by", "total", "--from", "2022")
        self.assertEqual([(r["year"], r["value"]) for r in data["results"]], [(2022, 5336), (2023, None), (2024, 6460), (2025, None)])
        self.assertEqual(data["results"][-1]["marker_meaning"], "not collected")
        self.assertIn("2023, 2025", data["meta"]["warnings"][0])
        self.assertTrue(data["results"][2]["revised"])

    def test_business_sector(self):
        for measure, value in (("businesses", 2265), ("staff", 19000), ("spending", 4088), ("05", 2265), ("5", 2265)):
            _, data = ask(REPLIES, "figures", "--measure", measure, "--by", "sector", "--name", "business", "--year", "2025")
            self.assertEqual([r["value"] for r in data["results"]], [value], measure)

    def test_question_for_businesses_has_no_total(self):
        _, data = ask(REPLIES, "figures", "--measure", "maintain position", "--by", "total")
        self.assertTrue(all(r["value"] is None for r in data["results"]))
        self.assertIn("--by sector", data["meta"]["warnings"][0])

    def test_2016_warning(self):
        self.assertTrue(any("2016" in w for w in ask(REPLIES, *SPENDING, "--by", "sector", "--from", "2016")[1]["meta"]["warnings"]))
        self.assertFalse(any("2016" in w for w in ask(REPLIES, *SPENDING, "--by", "sector", "--from", "2018")[1]["meta"]["warnings"]))

    def test_confidential_is_not_zero(self):
        _, data = ask(changed(b"12_Computer services,2025,1126", b"12_Computer services,2025,C"), *self.ARGS)
        self.assertEqual((data["results"][-1]["value"], data["results"][-1]["marker_meaning"], data["meta"]["complete"]), (None, "confidential", True))

    def test_gdp_share(self):
        _, data = ask(REPLIES, "gdp-share", "--sector", "business", "--name", "new zealand")
        self.assertEqual([(r["year"], r["value"]) for r in data["results"]][-2:], [(2024, 0.98), (2025, 0.95)])
        _, data = ask(REPLIES, "gdp-share", "--year", "2025")
        self.assertIn("Australia", data["meta"]["no_figure_for"])
        self.assertEqual([(r["country"], r["value"]) for r in data["results"]], [("New Zealand", None)])
        code, data = ask(REPLIES, "gdp-share", "--name", "Australia", "--year", "2025")
        self.assertEqual(code, 2)
        self.assertIn("no figures for 2025", data["error"]["message"])

    def test_measures(self):
        _, data = ask(REPLIES, "measures", "--match", "source of funds overseas")
        self.assertEqual([(m["code"], m["measure"]) for m in data["results"]],
                         [("09", "Source of Funds: Overseas"), ("09a", "Source of Funds: Overseas: Overseas organisation in the same group")])
        code, data = ask(REPLIES, "measures", "--match", "zebra")
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], True))
        self.assertIn("[spending]", text(REPLIES, "measures"))

    def test_odd_row_is_skipped_and_named(self):
        for new in (b"12_Computer services,2025,1.1bn", b"12_Computer services,2025,"):
            code, data = ask(changed(b"12_Computer services,2025,1126", new), *self.ARGS)
            self.assertEqual((code, len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 4, 1, False))
            self.assertIn("Computer services, 2025", data["meta"]["warnings"][-1])

    def test_changed_or_short_file(self):
        self.assertEqual(ask(changed(b"RD_Value", b"Amount"), *self.ARGS)[0], 6)
        self.assertEqual(ask({**REPLIES, SURVEY: fixture("survey.csv")[:-30]}, *self.ARGS)[0], 6)
        self.assertEqual(ask({**REPLIES, SURVEY: b"\n".join(fixture("survey.csv").splitlines()[:20]) + b"\n"}, *self.ARGS)[0], 6)

    def test_input_errors(self):
        for args in ([*SPENDING], [*SPENDING, "--by", "region"], [*SPENDING, "--by", "industry", "--name", "tourism"], [*SPENDING, "--by", "total", "--year", "2017"],
                     [*SPENDING, "--by", "total", "--from", "2030"], [*SPENDING, "--by", "total", "--from", "2010"], ["figures", "--measure", "overseas", "--by", "total"],
                     ["figures", "--measure", "92", "--by", "total"], ["figures", "--measure", "patents", "--by", "total"], ["gdp-share", "--name", "Narnia"]):
            self.assertEqual(ask(REPLIES, *args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
