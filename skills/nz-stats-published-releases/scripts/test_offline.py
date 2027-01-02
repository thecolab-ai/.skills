#!/usr/bin/env python3
"""Offline tests with one real list page, one release and one story, trimmed."""
import copy
import json
import unittest
from datetime import datetime
from unittest import mock

from offline_support import SourceFaults, ask, cli, fixture, page, page_fixture, text

NEWS = "https://www.stats.govt.nz/news/"
LIST = NEWS + "?categoryFiltersID=138,139"
RELEASE = "https://www.stats.govt.nz/information-releases/selected-price-indexes-november-2026/"
STORY = NEWS + "fuel-prices-fall-in-november/"
RAW = json.loads(fixture("list.json"))
REPLIES = {NEWS: page_fixture("list.json"), LIST: page_fixture("list.json"), RELEASE: page_fixture("release.json"), STORY: page_fixture("story.json")}


def listing(index: int, total: int, *dates: str, **paging: object) -> bytes:
    """One list page with an entry for each date."""
    return page({"Title": "News", "PaginatedBlockPages": [
        {"Title": f"Item {d}", "PageLink": f"/information-releases/item-{d}/", "PageDate": f"{d} 10:45:00", "MetaDescription": "Text"} for d in dates],
        "Pagination": {"pageStart": index * 12, "totalPages": total, "notLastPage": index + 1 < total, **paging}})


class Published(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("published", "--from", "2026-12-14", "--to", "2026-12-22")

    def setUp(self):
        now = datetime(2026, 12, 30, 9, 0, tzinfo=cli.nztime.NZ)
        patch = mock.patch.object(cli.nztime, "now", return_value=now)
        patch.start()
        self.addCleanup(patch.stop)

    def titles(self, payload):
        return [r["title"] for r in payload["results"]]

    def test_bad_entry_does_not_hide_other_dates(self):
        raw = copy.deepcopy(RAW)
        raw["PaginatedBlockPages"].insert(0, None)
        code, data = ask({LIST: page(raw)}, *self.ARGS)
        self.assertEqual((code, data["meta"]["complete"], data["meta"]["skipped_records"]), (0, False, 1))
        self.assertTrue(data["results"])

    def test_conflicting_last_page_flag(self):
        code, data = ask({LIST: listing(0, 3, "2026-12-20", notLastPage=False)}, *self.ARGS)
        self.assertEqual(code, 6)

    def test_clock_change(self):
        _, data = ask({LIST: listing(0, 1, "2026-09-27", "2026-09-26")}, "published", "--from", "2026-09-26")
        self.assertEqual([r["published"][-6:] for r in data["results"]], ["+13:00", "+12:00"])

    def test_price_index_topic_count(self):
        _, data = ask(REPLIES, "topics")
        self.assertEqual(sum("price index" in r["topic"].lower() for r in data["results"]), 4)

    def test_window_uses_new_zealand_dates(self):
        code, data = ask(REPLIES, "published", "--days", "14")
        self.assertEqual((code, len(data["results"]), data["meta"]["window"]["from"]), (0, 9, "2026-12-16"))
        self.assertEqual(data["results"][0]["published"], "2026-12-22T10:45:00+13:00")
        self.assertEqual({r["kind"] for r in data["results"]}, {"news", "release"})
        row = next(r for r in data["results"] if r["title"].startswith("Selected price"))
        self.assertIn("annual food prices increased 3.2 percent", row["summary"])

    def test_quiet_week_is_a_successful_empty_answer(self):
        code, data = ask(REPLIES, "published")
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], True))
        self.assertEqual(data["meta"]["newest_listed"]["published"][:10], "2026-12-22")
        self.assertIn("No matching rows", text(REPLIES, "published"))

    def test_topics_are_joined_and_unknown_ones_fail(self):
        url = LIST + "&topicFiltersID=160,149"
        code, data = ask({**REPLIES, url: REPLIES[LIST]}, "published", "--days", "14", "--topic", "employment and unemployment", "--topic", "migration")
        self.assertEqual((code, data["meta"]["topics"]), (0, ["Employment and unemployment", "Migration"]))
        self.assertEqual(ask(REPLIES, "published", "--topic", "jobs")[0], 2)
        self.assertEqual(len(ask(REPLIES, "topics")[1]["results"]), 64)

    def test_topic_with_no_entries(self):
        url = NEWS + "?categoryFiltersID=138&topicFiltersID=1900"
        empty = page({"Title": "News", "PaginatedBlockPages": []})
        code, data = ask({**REPLIES, url: empty}, "published", "--kind", "news", "--topic", "Marine")
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], True))
        self.assertEqual(ask({LIST: empty}, "published")[0], 6)

    def test_match(self):
        _, data = ask(REPLIES, "published", "--days", "14", "--match", "food prices")
        self.assertEqual(self.titles(data), ["Selected price indexes: November 2026"])
        self.assertEqual(data["meta"]["entries_in_window"], 9)
        self.assertEqual(ask(REPLIES, "published", "--match", "!!")[0], 2)

    def test_second_page_is_read_and_repeats_are_dropped(self):
        pages = {LIST: listing(0, 9, "2026-12-20", "2026-12-18"), LIST + "&start=12": listing(1, 9, "2026-12-18", "2026-12-15", "2026-11-01")}
        _, data = ask(pages, "published", "--from", "2026-12-15")
        self.assertEqual([r["published"][:10] for r in data["results"]], ["2026-12-20", "2026-12-18", "2026-12-15"])
        self.assertTrue(data["meta"]["complete"])
        _, data = ask(pages, "published", "--from", "2026-12-15", "--max-pages", "1")
        self.assertEqual((len(data["results"]), data["meta"]["complete"]), (2, False))
        self.assertIn("Stopped after 1 pages", data["meta"]["warnings"][0])

    def test_old_window_is_found_by_halving(self):
        days = [f"2026-{m:02d}-15" for m in range(12, 4, -1)]
        pages = {LIST + (f"&start={i * 12}" if i else ""): listing(i, 8, d) for i, d in enumerate(days)}
        _, data = ask(pages, "published", "--from", "2026-07-01", "--to", "2026-08-31")
        self.assertEqual([r["published"][:10] for r in data["results"]], ["2026-08-15", "2026-07-15"])
        self.assertTrue(data["meta"]["complete"])

    def test_list_limit_is_said(self):
        pages = {LIST: listing(0, 100, "2026-12-01"), LIST + "&start=1188": listing(99, 100, "2022-07-01")}
        for index in range(1, 99):
            pages[f"{LIST}&start={index * 12}"] = listing(index, 100, "2025-01-01")
        _, data = ask(pages, "published", "--from", "2022-01-01", "--to", "2022-12-31")
        self.assertEqual((len(data["results"]), data["meta"]["complete"]), (1, False))
        self.assertIn("1,200", data["meta"]["warnings"][0])

    def test_odd_entry_is_skipped_and_named(self):
        raw = copy.deepcopy(RAW)
        raw["PaginatedBlockPages"][1]["PageDate"] = ""
        code, data = ask({LIST: page(raw)}, *self.ARGS)
        self.assertEqual((code, data["meta"]["skipped_records"], data["meta"]["complete"]), (0, 1, False))
        self.assertIn("Fuel prices fall in November", data["meta"]["warnings"][0])

    def test_wrong_page_of_the_list(self):
        self.assertEqual(ask({LIST: listing(3, 9, "2026-12-20")}, "published")[0], 6)

    def test_bad_windows(self):
        for args in (["--from", "2026-12-20", "--to", "2026-12-01"], ["--from", "2027-02-01"], ["--to", "2026-12-01"], ["--from", "2026-13-01"],
                     ["--days", "3", "--from", "2026-12-01"], ["--days", "0"]):
            self.assertEqual(ask(REPLIES, "published", *args)[0], 2, args)

    def test_read_release_and_story(self):
        _, data = ask(REPLIES, "read", RELEASE)
        [row] = data["results"]
        facts = next(s for s in row["sections"] if s["heading"] == "Key facts")
        self.assertIn("Petrol | -7.8 | 25.0", facts["text"])
        self.assertIn("Transport group | ... | ...", facts["text"])
        self.assertIn("19 January 2027", row["next_release"])
        self.assertEqual(len(row["downloads"]), 2)
        self.assertFalse(any("enquir" in (s["heading"] or "") for s in row["sections"]))
        _, data = ask(REPLIES, "read", "/news/fuel-prices-fall-in-november")
        self.assertEqual((data["meta"]["complete"], len(data["results"][0]["charts_not_shown"])), (False, 2))

    def test_read_refuses_other_addresses(self):
        for url in ("https://example.com/news/x/", "/admin/pages/", "/news/", "http://www.stats.govt.nz/news/x/"):
            self.assertEqual(ask({}, "read", url)[0], 2, url)


if __name__ == "__main__":
    unittest.main()
