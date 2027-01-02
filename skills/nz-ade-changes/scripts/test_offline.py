#!/usr/bin/env python3
"""Offline tests with the change page of 25 November 2026, long lists shortened."""
import json
import unittest

from offline_support import SourceFaults, ask, fixture, page, page_fixture, text

URL = "https://www.stats.govt.nz/large-datasets/aotearoa-data-explorer-changes-by-date/"
REPLIES = {URL: page_fixture("page.json")}


def changed(old, new):
    raw = json.loads(fixture("page.json"))
    assert old in raw["PageBlocks"][1]["Content"], old
    raw["PageBlocks"][1]["Content"] = raw["PageBlocks"][1]["Content"].replace(old, new)
    return {URL: page(raw)}


class Changes(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = URL, REPLIES, ("changes",)

    def test_match_uses_same_case_and_punctuation_as_the_query(self):
        for query in ("CEN23_MAO_071", "iwi affiliation"):
            _, data = ask(REPLIES, "changes", "--match", query)
            self.assertIn("2025-11-11", [r["date"] for r in data["results"]])

    def test_until_before_coverage_is_partial(self):
        _, data = ask(REPLIES, "changes", "--until", "2024-01-01")
        self.assertFalse(data["meta"]["complete"])

    def test_headings_without_notice_text_are_a_source_error(self):
        body = page({"Title": "Changes", "PageBlocks": [{"Content": "<h3>1 May 2026: Update</h3>"}]})
        self.assertEqual(self.fail_with(body)[0], 6)

    def test_all_notices_newest_first(self):
        _, data = ask(REPLIES, "changes")
        dates = [r["date"] for r in data["results"]]
        self.assertEqual((len(dates), dates[0], dates[-1]), (14, "2026-11-25", "2025-10-10"))
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(data["results"][0]["title"], "Subnational population estimates: At 30 June 2026")
        self.assertTrue(data["results"][0]["url"].endswith("#Nov26"))
        self.assertTrue(data["meta"]["complete"])

    def test_two_notices_on_one_day(self):
        _, data = ask(REPLIES, "changes", "--since", "2026-09-11", "--until", "2026-09-11")
        self.assertEqual(len(data["results"]), 2)

    def test_list_stays_with_its_own_paragraph(self):
        _, data = ask(REPLIES, "changes", "--since", "2025-10-29", "--until", "2025-10-29")
        [row] = data["results"]
        lists = [p for p in row["parts"] if "items" in p]
        self.assertEqual(len(lists), 2)
        self.assertIn("have updated", lists[0]["text"])
        self.assertIn("remain unchanged", lists[1]["text"])

    def test_match_covers_table_names_and_text(self):
        _, data = ask(REPLIES, "changes", "--match", "correct error")
        self.assertEqual([r["date"] for r in data["results"]], ["2025-12-02"])
        _, data = ask(REPLIES, "changes", "--match", "territorial authority industry")
        self.assertEqual([r["date"] for r in data["results"]], ["2026-01-15"])

    def test_table_code(self):
        _, data = ask(REPLIES, "changes", "--table", "cen23_mao_071")
        found = data["results"][0]["parts"][-1]["items"][0]
        self.assertEqual(found["codes"], ["CEN23_MAO_071"])
        self.assertIn("//explore.data.stats.govt.nz/vis", found["url"])
        self.assertEqual(ask(REPLIES, "changes", "--table", "POPES_ERP_006")[1]["results"][0]["date"], "2026-03-09")

    def test_no_notice_is_an_empty_answer_that_proves_nothing(self):
        code, data = ask(REPLIES, "changes", "--table", "ABC_DEF_001")
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], True))
        self.assertIn("No notice names the code", data["meta"]["warnings"][0])
        self.assertIn("may still have changed", text(REPLIES, "changes", "--match", "zebra"))

    def test_before_the_first_notice_is_partial(self):
        _, data = ask(REPLIES, "changes", "--since", "2025-01-01")
        self.assertFalse(data["meta"]["complete"])
        self.assertIn("2025-10-10", data["meta"]["warnings"][0])

    def test_brief_and_limit(self):
        _, data = ask(REPLIES, "changes", "--brief", "--limit", "1")
        self.assertEqual((len(data["results"]), data["meta"]["rows_found"], data["meta"]["complete"]), (1, 14, False))
        self.assertEqual(data["results"][0]["parts"][0]["items_left_out"], 5)

    def test_odd_heading_is_skipped_and_named(self):
        for new in ("Late November: Subnational", "31 November 2026: Subnational"):
            code, data = ask(changed("25 November 2026: Subnational", new), "changes")
            self.assertEqual((code, len(data["results"]), data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 13, 1, False))
        self.assertEqual(ask(changed("<h3>", "<h5>"), "changes")[0], 6)

    def test_input_errors(self):
        for args in (["--table", "population"], ["--since", "2026-02-30"], ["--since", "2026-05-01", "--until", "2026-04-01"], ["--match", "?"], ["--limit", "0"]):
            self.assertEqual(ask(REPLIES, "changes", *args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
