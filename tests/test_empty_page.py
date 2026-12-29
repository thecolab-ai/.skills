"""An HTML page only counts as empty when it displays, wholly and finally, its own notice for the search asked."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import empty_page

ROOT = Path(__file__).resolve().parent.parent

NOTICE = "No results found"
ANSWER = f"<div id=answer><p>{NOTICE}</p></div>"


def page(answer: str = ANSWER, *, head: str = "", before: str = "", after: str = "", field: str = "<input name=q value='kea'>") -> str:
    return (f"<!doctype html><html><head><title>Register</title>{head}</head><body><form>{field}</form>{before}"
            f"<main>{answer}</main>{after}</body></html>")


def check(text: str, **kw) -> None:
    empty_page.check(text, **{"region": "#answer", "notice": NOTICE, "fields": {"q": "kea"}, **kw})


class Case(unittest.TestCase):
    def refused(self, text: str, message: str = "", **kw) -> None:
        with self.assertRaisesRegex(ValueError, message):
            check(text, **kw)

    def each_refused(self, pages, message: str = "", **kw) -> None:
        for text in pages:
            with self.subTest(text=text):
                self.refused(text, message, **kw)


class CompletionTests(Case):
    def test_populated_rows_can_recover_from_damaged_text(self):
        text = page("<article>Dam�ged</article><article>Good</article>")
        empty_page.whole_list(text)
        self.assertRaises(ValueError, empty_page.whole, text)
        self.refused(page(after="<p>�</p>"), "Incomplete")

    def test_query_errors_outside_the_notice(self):
        for message in ("Error: Could not run query.", "Could not execute the search.", "Error: Invalid parameter"):
            self.refused(page(before=f"<p>{message}</p>"), "loading problem")

    def test_json_query_errors(self):
        with self.assertRaises(ValueError):
            empty_page.no_error({"results": [], "message": "Error: Could not run query."})

    def test_positive_range_anywhere_contradicts_empty(self):
        for line in ("Results 1 - 10 of 10", "Items 1–2 of 20", "Products 0 of 15"):
            self.refused(page(after=f"<p>{line}</p>"), "also")
        check(page(after="<p>Results 0 of 0</p>"))

    def test_search_echo_must_match_in_full(self):
        self.refused(page(f"<div id=answer><h2>Results for kea bird</h2>{NOTICE}</div>"), "different search")

    def test_conflicting_headings_outside_results(self):
        text = page(before="<h1>Results for kea</h1><h2>Results for tui</h2>")
        self.refused(text, "different search")
        self.refused(text, "different search", fields=None, heading="Results for kea")

    def test_filter_container_cannot_hide_listings(self):
        listing = '<div class="filtered-results"><article><a href="/1">Kea Lodge</a></article></div>'
        self.refused(page(ANSWER.replace("</div>", listing + "</div>")), "also shows")

    def test_notice_fragment_is_not_a_second_notice(self):
        self.refused(page(ANSWER.replace("</div>", "<a href='/1'>Found</a></div>")), "also shows")

    def test_notice_sharing_a_line(self):
        notice = NOTICE + "."
        for text in ("Kea Lodge. No results found.", "No results found. Kea Lodge."):
            self.refused(page(ANSWER.replace(NOTICE, text)), "also shows", notice=notice)
        check(page(ANSWER.replace(NOTICE, "No results found. Try different keywords.")), notice=notice)

    def test_hidden_or_pending_notice(self):
        answer = ANSWER.replace("<p>", "<p class=note>")
        self.refused(page(answer, head='<style>[class="NOTE" i]{display:none}</style>'))
        check(page(answer, head='<style>[class="NOTE" s]{display:none}</style>'))
        self.refused(page(ANSWER.replace("</div>", "<section><div class=skeleton></div></section></div>")))

    def test_unfinished_list(self):
        for extra in ("<p>Page 1 of 3</p>", "<div data-next-cursor=abc123></div>", "<a href='?cursor=abc123'>Older</a>", "<section><div>"):
            self.refused(page(after=extra))
            with self.assertRaises(ValueError):
                empty_page.whole_list(page("<article>One</article>", after=extra))
        empty_page.whole_list(page(after="<p>Page 3 of 3</p>"))

    def test_failure_flags(self):
        for flag in ({"success": 0}, {"timeout": "true"}):
            with self.assertRaises(ValueError):
                empty_page.no_error(flag)
        empty_page.no_error({"success": 1, "timeout": 30})


class AcceptedTests(Case):
    def test_a_displayed_finished_empty_answer_passes(self):
        check(page())
        check(page("<div id=answer><h2>No&nbsp;results <b>found</b></h2><ul><li>Check the spelling<li>Try fewer words</ul></div>"))
        check(page() + "\n<!-- cached -->\n<script>track()</script>")
        check(page(field="<input type=search name=q value=' KEA '>"))
        check(page(field="<select name=q><option value=''>Any<option value=kea selected>Kea</select>"))

    def test_scripts_and_styles_about_other_things_do_not_count(self):
        check(page(head="<style>/* .x{ */ .menu,.a .b>c{display:none} @media print{#answer{display:none}} p{color:red}</style>"))
        check(page(before="<script>'<div hidden>'; 'Unable to load'</script><noscript>Unable to load without scripts</noscript>"))
        check(page(before="<svg><path d='M0'/><g/></svg><template><div class=next>Loading...</div></template>"))
        check(page(after="<p>Getting here</p><p>Loading zones</p><p>Updating your details</p><p>Open until 5</p>"))
        check(page("<div id=answer class='hidden lg:block field--label-hidden overflow-hidden'><p>No results found</p></div>"))

    def test_known_damage_is_named_exactly(self):
        text = page(before="<div id=side></b></div>")
        self.refused(text, "Malformed page: </b> not opened in <div#side>")
        check(text, damage=("</b> not opened in <div#side>",))
        self.refused(text, "Malformed", damage=("</b> not opened in <div#menu>",))
        check(page(), damage=("</b> not opened in <div#side>",))
        self.refused(page(before="<div id=side></b></b></div>"), "Malformed", damage=("</b> not opened in <div#side>",))
        inside = page(f"<div id=answer><p>{NOTICE}</p></b></div>")
        self.refused(inside, "Malformed results area", damage=("</b> not opened in <div#answer>",))


class DisplayedTests(Case):
    """Blocking points 1 and 2: the notice must be displayed where the source displays it."""

    def test_a_region_inside_something_inert_or_hidden_is_refused(self):
        self.each_refused([page(wrap[0] + ANSWER + wrap[1]) for wrap in (
            ("<!--", "-->"), ("<!-- x -- >", "-->"), ("<script type=text/template>", "</script>"), ("<template>", "</template>"),
            ("<noscript>", "</noscript>"), ("<textarea>", "</textarea>"), ("<iframe>", "</iframe>"), ("<div hidden>", "</div>"),
            ("<div hidden=until-found>", "</div>"), ("<section style='DISPLAY : none'>", "</section>"),
            ("<div style='visibility:hidden'>", "</div>"), ("<div style='opacity:0'>", "</div>"), ("<div style='display:/**/none'>", "</div>"),
            ("<div style='--d:none;display:var(--d)'>", "</div>"), ("<div style='scale: 0'>", "</div>"),
            ("<div style='height:0;overflow:hidden'>", "</div>"), ("<div style='position:absolute;left:-9999px'>", "</div>"),
            ("<div style='transform: scale(0)'>", "</div>"), ("<div aria-hidden=true>", "</div>"),
            ("<details><summary>Help</summary>", "</details>"), ("<dialog>", "</dialog>"), ("<div popover>", "</div>"),
            ("<div class=d-none>", "</div>"), ("<div class='box is-hidden'>", "</div>"), ("<div class='notice--hidden'>", "</div>"),
            ("<div class=sr-only>", "</div>"), ("<div x-show='empty'>", "</div>"), ("<div v-cloak>", "</div>"), ("<div ng-if=x>", "</div>"),
            ("<object>", "</object>"), ("<video>", "</video>"), ("<svg><foreignObject>", "</foreignObject></svg>"))])
        check(page("<details open><summary>Results</summary>" + ANSWER + "</details>"))
        check(page("<dialog open>" + ANSWER + "</dialog>"))

    def test_a_notice_hidden_by_an_embedded_stylesheet_is_refused(self):
        for rule in ("#answer{display:none}", ".gone , #answer p{ Display : NONE !important }", "main>div{visibility:hidden}",
                     "@media screen and (min-width:1px){#answer{display:none}}", "@supports (display:grid){@layer a{p{opacity:0}}}",
                     "main{& p{display:none}}", "body:not(.ready) p{display:none}", "/* } */ [id=answer]{display:none}",
                     "form+main p{max-height:0;overflow:hidden}", "*{font-size:0}", "[id^='ans']{clip-path:inset(50%)}",
                     "a{content:'}'} p{display:none", "#answer{color:red;display:none}", "p{text-indent:-9999px}",
                     "#\\61 nswer{display:none}", "#answer{d\\69splay:none}", ":root{--d:none}#answer{display:var(--d)}",
                     ":is(#answer,.x){display:none}", "p{color:rgba(0, 0, 0, 0)}", "p{filter: opacity(0)}", "p{opacity: .01}"):
            with self.subTest(rule=rule):
                self.refused(page(head=f"<style>{rule}</style>"), "not displayed|visibly")
                self.refused(page(after=f"<style>{rule}</style>"), "not displayed|visibly")
        self.refused(page(head="<style>@import url(data:text/css,p{});</style>"), "Unreadable")
        self.refused(page(head="<link rel=stylesheet href='data:text/css,%23answer%7Bdisplay:none%7D'>"), "not displayed")
        check(page(head="<template><style>p{display:none}</style></template><style media=print>p{display:none}</style>"))

    def test_the_notice_must_be_a_whole_line_of_the_region(self):
        self.refused(page(f"<div id=answer><p>If you see {NOTICE}, call us</p></div>"), "visibly")
        self.refused(page(f"<div id=answer></div><p>{NOTICE}</p>"), "visibly")
        self.refused(page("<div id=answer><select><option>No results found</select></div>"), "visibly")
        self.refused(page(f"<div id=answer><img alt='{NOTICE}'></div>"), "visibly")
        self.refused(page(ANSWER + ANSWER), "one results area")
        self.refused(page(""), "one results area")
        self.refused(page(), "No notice", notice=" ")

    def test_a_contradicting_count_is_refused(self):
        for line in ("35 results", "Showing 1 to 10 of 35 results", "1 record found", "Page 1 of 3 results", "12 products",
                     "Results 1 - 10 of 57", "Found 57", "57 matching records"):
            self.refused(page(f"<div id=answer><p>{line}</p><p>{NOTICE}</p></div>"), "also|Unread next page")
        self.refused(page(before="<p>57 results found</p>"), "and also")
        for line in ("35 results for kea", "We found 35 results for kea", "35+ results", "Results: 35", "Total results: 35", "35 cameras found",
                     "Showing 1-10 of 35 cameras"):
            self.refused(page(f"<div id=answer><h2>{line}</h2><p>{NOTICE}</p></div>"), "also")
            self.refused(page(before=f"<p>{line}</p>"), "also")

    def test_only_the_notice_may_stand_in_the_region(self):
        """A leftover notice beside entries whose markup has changed."""
        for extra in ("<ul><li class=product><a href=/used-canon>Canon</a> $500</li></ul>", "<h3><a href=/used-canon>Used Canon</a></h3>",
                      "<table><tr><td>990001</td><td>Example, A</td></tr></table>", "<p>Phone 09 123 4567</p>"):
            self.refused(page(f"<div id=answer><p>{NOTICE}</p>{extra}</div>"), "also shows")
        check(page(f"<div id=answer><p>0 results</p><h2>Cameras</h2><label>Brand</label><p>{NOTICE}</p><p>Try using fewer filters, "
                   "or clear all filters.</p><p>Phone 09 123 4567</p></div>"), aside=("Phone 09 123 4567",))
        menu = "<div class=menu><a href=/a>Beans</a></div>"
        check(page(f"<div id=answer>{menu}<p>{NOTICE}</p></div>"), beside=("div.menu",))

    def test_a_populated_page_that_shows_part_of_its_list_is_refused(self):
        for line in ("Showing 1\u201312 of 40 results", "Showing 1 to 2 of 35 results", "Only the first 2 results are shown", "Showing 13 of 60 shows",
                     "Displaying 1 - 50 of 165", "1-20 of 45 products", "Results 1 - 10 of 57"):
            self.assertRaises(ValueError, empty_page.whole_list, page(f"<p>{line}</p><article>One</article>"))
        for line in ("Showing 1\u201312 of 12 results", "Showing 40 of 40 products", "Showing 41 - 45 of 45 results", "Open 5 of 7 days", "Level 2 of 9"):
            empty_page.whole_list(page(f"<p>{line}</p><article>One</article>"))
        for button in ("<button>Load more shows</button>", "<button class=load-more>More</button>", "<button>Load more cameras</button>"):
            self.assertRaises(ValueError, empty_page.whole_list, page(f"<article>One</article>{button}"))
        for words in ("This item is currently unavailable", "This product is unavailable", "Some products are temporarily unavailable"):
            empty_page.whole_list(page(f"<article>{words}</article>"))

    def test_more_ways_to_say_that_a_search_failed(self):
        for words in ("There has been a critical error on this website.", "Fatal error: out of memory", "Search terms must be at least 5 characters",
                      "Rate limit exceeded", "Search is currently turned off", "The search service is down", "Bad gateway", "You have been blocked",
                      "Results limited to the first 100"):
            self.refused(page(after=f"<p>{words}</p>"), "loading problem")



class WholeTests(Case):
    """Blocking points 1 and 2: damage anywhere means the page cannot be trusted."""

    def test_an_incomplete_page_is_refused(self):
        text = page()
        self.each_refused([text[:-7], text[:-1], text[:len(text) // 2], text.replace("</html>", "<!--</html>"), text.replace("Register", "Regi\0ster"),
                           text.replace("Register", "Regist\ufffder"), text + "<p>more", text + "<", text + "<div"])

    def test_damage_anywhere_is_refused(self):
        for bad in ("<div>", "</div>", "<div hidden/>", "<span/>", "<table><tbody><tr></tbody></table>", "<table><tr><td></table>",
                    "<table><tbody></tr></tbody></table>", "<table><tr><td>a</td></tr>stray</table>", "<table><div>x</div></table>",
                    "<form><form></form>", "<a href=x><a href=y></a></a>", "<p><span><div></div></p>", "<html>", "<body>",
                    "<td>x</td>", "<b>", "<textarea>", "<script>", "<!-- open", "<div class='a", "<plaintext>", "<ul><li><b></ul>"):
            with self.subTest(bad=bad):
                self.refused(page(before=bad))
                self.refused(page(after=bad))

    def test_an_invalid_self_closing_element_still_hides_what_follows(self):
        self.refused(page(f"<div id=answer><div hidden/><p>{NOTICE}</p></div>"))
        self.assertNotIn(NOTICE, empty_page.visible(f"<div hidden/><p>{NOTICE}</p>"))

    def test_browsers_close_some_elements_themselves(self):
        self.refused(page(before="<p hidden>x<div>Unable to load</div>"), "loading problem")
        self.refused(page(before="<ul><li hidden>x<li>Unable to load</ul>"), "loading problem")
        self.assertEqual(empty_page.visible("<!-->a<!--->b<!-- x --!>c<![CDATA[ x > d ]]>"), "abcd ]]>".replace("cd", "c d"))

    def test_failure_text_is_refused_anywhere(self):
        for words in ("Board unavailable", "Unable to load facility results", "Please try again later", "Search failed",
                      "Sorry, we couldn\u2019t retrieve the list", "An error occurred", "The results could not be loaded",
                      "Results may be incomplete", "Your session has expired", "The request timed out", "Problem loading results",
                      "503 Service Temporarily Unavailable", "HTTP Error 500", "Something broke. Reload the page.", "No connection to the database",
                      "Results are not available at this time", "JavaScript is required to view results", "The register is being upgraded",
                      "Only the first 100 records were searched", "Please log in to see results", "Un\u200bable to&#32;load", "Una<b>ble to lo</b>ad"):
            with self.subTest(words=words):
                self.refused(page(before=f"<p>{words}</p>"), "loading problem")
                self.refused(page(after=f"<p>Sorry. <b>{words}</b></p>"), "loading problem")
        check(page(after="<p>Unable to load the chat</p>"), aside=("Unable to load the chat",))

    def test_a_page_still_loading_is_refused(self):
        """Blocking point 3."""
        for words in ("The search is still loading", "Loading...", "Loading\u2026", "Loading", "Loading results", "Please wait",
                      "Searching the register...", "Results are being updated", "Search in progress", "Results will appear shortly",
                      "The list has not finished loading", "Just a moment", "We are still searching", "Fetching vessels . . ."):
            with self.subTest(words=words):
                self.refused(page(f"<div id=answer><p>{NOTICE}</p><p>{words}</p></div>"), "not finished|loading problem")
                self.refused(page(before=f"<div>{words}</div>"), "not finished|loading problem")
        for busy in ("<div aria-busy=true></div>", "<progress></progress>", "<div role=progressbar></div>"):
            self.refused(page(after=busy), "not finished")
        self.refused(page(f"<div id=answer><p>{NOTICE}</p><img alt='Loading results' src=x></div>"), "reports a problem")
        self.refused(page(before="<div role=status aria-label='Loading results'></div>"), "reports a problem")
        self.refused(page(head="<meta http-equiv=refresh content='1;url=/results'>"), "move on")
        self.refused(page(f"<div id=answer><p>{NOTICE}</p><iframe src=/results></iframe></div>"), "another page")
        self.refused(page(f"<div id=answer><template shadowrootmode=open>x</template><p>{NOTICE}</p></div>"), "cannot be read")
        self.refused(page(f"<div id=answer class='list is-loading'><p>{NOTICE}</p></div>"), "not finished")


class QueryTests(Case):
    """Blocking point 5: only the search field or a line about the search says what was asked."""

    def test_only_the_current_field_value_counts(self):
        self.each_refused([page(field=field) for field in (
            "<input name=q value=tui>", "<input name=q value=kealand>", "<input type=hidden name=q value=kea>",
            "<input name=q placeholder=kea>", "<input name=q>", "<input name=other value=kea>", "<span>kea</span>",
            "<input name=q value=kea><input type=hidden name=q value=tui>", "<div hidden><input name=q value=kea></div>",
            "<select name=q><option value=''>Any<option value=kea>Kea</select>", "<input type=submit name=q value=kea>",
            "<input type=checkbox name=q value=kea>", "<template><input name=q value=kea></template>")], "different search")
        check(page(field="<input type=radio name=q value=tui><input type=radio name=q value=kea checked>"))

    def test_every_filter_must_be_shown(self):
        text = page(field="<input name=q value=kea><select name=area><option value=''>All<option value=2 selected>Two</select>")
        check(text, fields={"q": "kea", "area": "2"})
        self.refused(text, "different search", fields={"q": "kea", "area": "3"})
        self.refused(text.replace(" selected", ""), "different search", fields={"q": "kea", "area": "2"})

    def test_a_line_about_another_search_is_refused(self):
        for line in ("Search results for tui", "You searched for 'tui'", "Results for: tui"):
            self.refused(page(f"<div id=answer><h2>{line}</h2><p>{NOTICE}</p></div>"), "different search")
        check(page(f"<div id=answer><h2>Search results for \u201cKea\u201d</h2><p>{NOTICE}</p></div>"))

    def test_a_heading_can_say_what_was_asked(self):
        text = page(before="<h1>Results for \u201ckea\u201d</h1>", field="")
        check(text, fields=None, heading="Results for kea")
        self.refused(text, "different search", fields=None, heading="Results for tui")
        self.refused(text.replace("<h1>", "<h1 hidden>"), "different search", fields=None, heading="Results for kea")


class NextPageTests(Case):
    """Blocking point 4: any working way on to more results, and nothing else."""

    MORE = (
        "<a rel='next' href='?p=2'>2</a>", '<a href="?p=2" rel="nofollow next">2</a>', "<link href='?p=2' rel=NEXT>",
        "<a class='next page-numbers' href='?p=2'>&rarr;</a>", '<a href="?p=2" aria-label="Next page">&gt;</a>',
        '<a href="?p=2"><span>Next</span> &raquo;</a>', '<ul><li class="next"><a href="?p=2">&raquo;</a></li></ul>',
        "<a href='/more'>Load more</a>", "<button data-href='?page=2'>Next</button>", "<button class=next data-page=2>&gt;</button>",
        "<button>Load more</button>", "<button onclick='go(2)'>Show more results</button>", "<a href='#' data-url='/x?page=2'>Next</a>",
        "<nav class=pagination><a href='/list/b'>2</a></nav>", "<ul class=pager><li><span>1</span><li><a href='?from=10'>2</a></ul>",
        "<nav aria-label=Pagination><button>Next</button></nav>", "<a href='?page=2'>2</a>", "<a href='/list/page/2'>2</a>",
        "<a href='?p=2'><img alt='Next page' src=x></a>", "<div class=pages><a href='?s=20'>Page 3</a></div>",
        "<div class=load-more data-url='/x?page=2'>More</div>", "<span role=link data-href='?page=2'>Next</span>",
        "<noscript><a href='?page=2'>Next</a></noscript>", "<div class=carousel><a rel=next href='?page=2'>2</a></div>",
        "<input type=submit value='Next page' formaction='?page=2'>", "<nav class=pagination><a href='/r/b'>&rsaquo;</a></nav>",
        "<a href='?page=9'>Last</a>", "<a href=\"javascript:__doPostBack('grid','Page$2')\">2</a>",
        "<div class=infinite-scroll data-next-page='/x?page=2'></div>",
    )
    # Refused beside an empty notice, but too common on ordinary pages to refuse a populated one.
    STRICT = (
        "<button class=next>&gt;</button>", "<a href='javascript:goTo(2)'>2</a>", "<a href='?page=2'>Panuku</a>",
        "<nav class=pagination><a href='/r/b'><svg></svg></a></nav>", "<select name=page><option selected>1<option>2</select>",
    )
    OTHER = (
        "<a rel='nextdoor' href='/x'>x</a>", "<a href='/x'>Next of kin</a>", "<a class=next href='#'>Next</a>",
        "<li class='next disabled'><a href='/x'>&raquo;</a></li>", "<!-- <a rel=next href='?p=2'>2</a> -->",
        "<button class='slick-next'>Next</button>", "<a class='context' href='/x'>x</a>", "<div class='prev-next'><a href='/x'>PREV</a></div>",
        "<template><a rel=next href='?page=2'>Next</a></template>", "<script type=text/x><a rel=next href='?page=2'>Next</a></script>",
        "<div class='carousel'><a class='carousel-control-next' href='#promo'>Next</a><a class=next href='/promo'>Next</a></div>",
        "<div class=swiper><button class=next data-href='/promo'>Next</button></div>", "<button disabled class=next data-href='?page=2'>Next</button>",
        "<nav class=pagination><a href='?page=1'>1</a></nav>", "<nav class=pagination><a aria-disabled=true href='?page=2'>Next</a></nav>",
        "<a href='/floors/2'>2</a>", "<a href='/guides'>See more</a>", "<a class=next href='javascript:void(0)'>Next</a>",
        "<nav class=pagination><a href='?page=1'>1</a><span class=current>2</span></nav>",
    )

    def test_any_way_on_is_found(self):
        for link in self.MORE:
            with self.subTest(link=link):
                self.assertTrue(empty_page.next_page(page(after=link)))
                with self.assertRaisesRegex(ValueError, "Unread next page"):
                    empty_page.whole_list(page(after=link))
                self.refused(page(after=link), "next page")

    def test_doubtful_ways_on_are_refused_beside_an_empty_notice(self):
        for link in self.STRICT:
            with self.subTest(link=link):
                self.refused(page(after=link), "next page")
                empty_page.whole_list(page(after=link))

    def test_other_links_are_not_next_pages(self):
        for link in self.OTHER:
            with self.subTest(link=link):
                self.assertIsNone(empty_page.next_page(page(after=link)))
                check(page(after=link))

    def test_the_page_read_is_the_current_one(self):
        links = "<nav class=pagination>" + "".join(f"<a href='?page={n}'>{n}</a>" for n in (1, 2, 3)) + "</nav>"
        self.assertEqual(empty_page.next_page(page(after=links), current=2), "?page=3")
        self.assertIsNone(empty_page.next_page(page(after=links), current=3))
        self.assertEqual(empty_page.next_page(page(after="Page 1 of 3" + links)), "?page=2")
        marked = links.replace(">3<", " aria-current=page>3<")
        self.assertIsNone(empty_page.next_page(page(after=marked)))

    def test_a_list_that_did_not_load_in_full_is_refused(self):
        """Blocking point 10: a failure after the first card."""
        for words in ("Unable to load more listings", "Sorry, some results could not be loaded.", "Results are temporarily unavailable",
                      "Failed to load", "Something went wrong", "The remaining properties failed to load", "Error loading products",
                      "Results are still loading", "Couldn\u2019t load the events", "Service unavailable"):
            with self.subTest(words=words):
                text = page("<article>One</article>", after=f"<p>{words}</p>")
                for read in (empty_page.loaded, empty_page.next_page, empty_page.whole_list):
                    self.assertRaisesRegex(ValueError, "did not load", read, text)
                empty_page.whole_list(text, aside=(empty_page.visible(f"<p>{words}</p>"),))
        for cut in ("</html>", "</body></html>"):
            self.assertRaisesRegex(ValueError, "Incomplete", empty_page.whole_list, page("<article>One</article>").replace(cut, "<!--" + cut + "-->"))
        for words in ("Loading zones", "Unavailable", "Booked out, unable to attend", "Stock unavailable", "Size 9 currently unavailable"):
            empty_page.whole_list(page(f"<article>{words}</article>"))

    def test_every_page_of_a_longer_list_is_checked(self):
        """A skill that runs ``whole_list`` only on the last page must still run ``loaded`` on the others."""
        for path in sorted(ROOT.glob("skills/*/scripts/cli.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for number, line in enumerate(lines):
                if "empty_page.whole_list(" not in line:
                    continue
                indent = len(line) - len(line.lstrip())
                above = next(text for text in reversed(lines[:number]) if text.strip() and len(text) - len(text.lstrip()) < indent)
                if above.lstrip().startswith(("if ", "elif ", "else")):
                    self.assertIn("empty_page.loaded(", "\n".join(lines[:number]), path.parents[1].name)

    def test_a_notice_above_another_list(self):
        text = page(after="<article>35 results</article><a rel=next href='?page=2'>2</a>")
        self.refused(text, "next page")
        check(text, other_list=True)
        self.refused(text.replace("35 results", "Unable to load results"), "loading problem", other_list=True)


class BlankTests(unittest.TestCase):
    def test_only_a_finished_page_with_a_bare_list_area_is_blank(self):
        empty_page.blank(page("<ul id=answer> </ul>"), region="#answer")
        for text in (page("<ul id=answer><li></ul>"), page("<ul id=answer>x</ul>"), page("<ul id=answer hidden></ul>"),
                     page(""), page("<!--<ul id=answer></ul>-->"), page("<template><ul id=answer></ul></template>"),
                     page("<ul id=answer></ul>", after="<p>Service unavailable</p>"), page("<ul id=answer></ul>", after="</b>"),
                     page("<ul id=answer></ul>", after="<p>Loading...</p>"), page("<ul id=answer></ul>")[:-7],
                     page("<ul id=answer></ul>", after="<button data-href='?page=9'>Next</button>")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                empty_page.blank(text, region="#answer")


class JsonTests(unittest.TestCase):
    """Blocking point 11: an error sent beside an empty list."""

    def test_an_error_beside_the_data_is_refused(self):
        for data in ({"products": [], "error": "x"}, {"resources": {"results": {"products": []}, "error": {"message": "x"}}},
                     {"resources": {"results": {"products": [], "errors": ["x"]}}}, [{"results": [], "error": "x"}, {"results": []}],
                     {"success": False, "results": []}, {"status": "error", "data": []}, {"items": [], "partial": True},
                     {"features": [], "exceededTransferLimit": True}, {"hits": [], "timed_out": True}, {"items": [], "hasErrors": True},
                     {"items": [], "message": "Service unavailable"}, {"items": [], "warnings": ["Unable to load two feeds"]},
                     {"items": [], "error_code": 500}, {"status": "pending", "items": []}, {"items": [], "message": "Rate limit exceeded"},
                     {"status": 500, "items": []}, {"statusCode": 503, "data": []}, {"items": [], "has_more": True},
                     {"_shards": {"failed": 1}, "hits": {"hits": []}}):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, "reports a problem"):
                empty_page.no_error(data)

    def test_a_clean_reply_is_returned(self):
        for data in ({"products": []}, {"error": None, "errors": [], "success": True, "items": []}, {"timeout": 30, "items": []},
                     {"status": "ok", "error_code": 0}, [{"status": "Pending", "message": "Unable to attend"}, {"status": "failed"}], []):
            with self.subTest(data=data):
                self.assertIs(empty_page.no_error(data), data)
        self.assertTrue(empty_page.no_error({"error": True}, ignore=("error",)))


if __name__ == "__main__":
    unittest.main()
