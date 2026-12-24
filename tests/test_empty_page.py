"""An HTML page only counts as empty when it visibly, wholly and finally says so."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import empty_page

NOTICE = "No results found"


def page(body: str = f"<p>{NOTICE} for kea.</p>", extra: str = "") -> str:
    return (f"<html><head><title>Register</title></head><body><main><input name=q value='kea'>{body}</main>"
            f"{extra}</body></html>")


class CheckTests(unittest.TestCase):
    def refused(self, text: str, message: str, **kw) -> None:
        with self.assertRaisesRegex(ValueError, message):
            empty_page.check(text, **{"notice": NOTICE, "query": "kea", **kw})

    def test_visible_finished_empty_page_passes(self):
        empty_page.check(page(), notice=NOTICE, query="KEA")
        empty_page.check(page("<ul><li>No&nbsp;results <b>found</b><li>Try kea</ul>"), notice=NOTICE, query="kea")
        empty_page.check(page() + "\n<!-- cached -->\n", notice=NOTICE)

    def test_hidden_notice_is_refused(self):
        for body in (f"<!-- {NOTICE} -->", f"<script>var a='{NOTICE}'</script>", f"<template>{NOTICE}</template>",
                     f"<p hidden>{NOTICE}</p>", f"<p style='display : none'>{NOTICE}</p>",
                     f"<div class='box d-none'><p>{NOTICE}</p></div>", f"<noscript>{NOTICE}</noscript>"):
            self.refused(page(body), "does not visibly say")

    def test_other_query_is_refused(self):
        self.refused(page().replace("kea", "tui"), "different search")
        self.refused(page().replace("kea", "kealand"), "different search")
        self.refused(page(f"<p>{NOTICE}</p>").replace("<input name=q", "<input type=hidden name=q"), "different search")

    def test_failure_text_is_refused(self):
        for words in ("Board unavailable", "Unable to load facility results", "Please try again later",
                      "Search failed", "Sorry, we couldn\u2019t retrieve the list", "An error occurred"):
            self.refused(page(f"<p>{NOTICE} for kea</p><p>{words}</p>"), "loading problem")
        empty_page.check(page(extra="<script>'Unable to load'</script>"), notice=NOTICE)

    def test_damaged_markup_is_refused(self):
        self.refused(page()[:-9], "Incomplete")
        for body in ("<table><tbody><tr></tbody></table>", "<table><tbody></tr></tbody></table>", "<div>", "</div>",
                     "<table><tr><td></table>"):
            self.refused(page(f"<p>{NOTICE} for kea</p>{body}"), "Malformed")

    def test_region_limits_wording_and_damage_but_not_paging(self):
        text = page(extra="<div><p>Phone line unavailable</p>")
        self.refused(text, "Malformed")
        region = f"<p>{NOTICE}</p>"
        empty_page.check(text, region=region, notice=NOTICE, query="kea")
        self.refused(text.replace("</body>", "<a rel=next href='?p=2'>2</a></body>"), "next page", region=region)


class NextPageTests(unittest.TestCase):
    def test_any_form_of_next_link_is_found(self):
        for link in ("<a rel='next' href='?p=2'>2</a>", '<a href="?p=2" rel="nofollow next">2</a>',
                     "<link href='?p=2' rel=NEXT>", "<a class='next page-numbers' href='?p=2'>&rarr;</a>",
                     '<a href="?p=2" aria-label="Next page">&gt;</a>', '<a href="?p=2"><span>Next</span> &raquo;</a>',
                     '<ul><li class="next"><a href="?p=2">&raquo;</a></li></ul>', "<a href='/more'>Load more</a>"):
            with self.subTest(link=link):
                self.assertTrue(empty_page.next_page(page(extra=link)))
                with self.assertRaisesRegex(ValueError, "Unread next page"):
                    empty_page.no_next_page(page(extra=link))

    def test_other_links_are_not_next_pages(self):
        for link in ("<a rel='nextdoor' href='/x'>x</a>", "<a href='/x'>Next of kin</a>", "<a class=next href='#'>Next</a>",
                     "<li class='next disabled'><a href='/x'>&raquo;</a></li>", "<!-- <a rel=next href='?p=2'>2</a> -->",
                     "<button class='slick-next'>Next</button>", "<a class='context' href='/x'>x</a>",
                     "<div class='prev-next'><a href='/x'>PREV</a></div>"):
            with self.subTest(link=link):
                self.assertIsNone(empty_page.next_page(page(extra=link)))


if __name__ == "__main__":
    unittest.main()
