#!/usr/bin/env python3
"""Offline checks on saved pages, then two live requests."""
from __future__ import annotations

from datetime import date
from unittest.mock import patch

import cli
import runtime
import studylink
import winews
from check_tools import FIXTURES, failures, invoke, live


def saved(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_text(encoding="utf-8")


WI, WI2, SL = winews.NEWS, winews.NEWS + "?start=10", studylink.NEWS
SL2026, SL2025 = SL.replace("index", "index-2026"), SL.replace("index", "index-2025")
HARDSHIP = SL.replace("index", "2026/proposed-eligibility-changes-to-jobseeker-support-student-hardship")
MEDICAL = WI + "/renewing-medical-information"
PAGES = {WI: saved("wi-news"), WI2: saved("wi-news-page-2"), SL: saved("sl-news"), SL2026: saved("sl-2026"),
         SL2025: saved("sl-2025"), HARDSHIP: saved("sl-notice"), MEDICAL: saved("wi-notice")}


def ask(*args, pages: dict | None = None, on: date = date(2026, 12, 30)):
    """Answer from the saved pages as on a given day. ``None`` makes a page fail."""
    saved_pages = {**PAGES, **(pages or {})}

    def reply(url, **_options):
        if saved_pages.get(url) is None:
            raise runtime.nzfetch.FetchError("timed out")
        return saved_pages[url].encode(), "text/html", url

    with patch.object(runtime.nzfetch, "fetch_bytes", side_effect=reply), patch.object(cli, "today", return_value=on):
        return invoke(cli, *args)


def check_news() -> None:
    code, data = ask("news")
    rows = data["results"]
    assert code == 0 and not data["meta"]["partial"] and data["meta"]["latest_data"] == "2026-12-16"
    assert [row["published"] for row in rows] == sorted((row["published"] for row in rows), reverse=True)
    # The "Top story" label is not part of the title.
    assert rows[0]["title"] == "Summer season queries" and rows[0]["site"] == "StudyLink" and rows[0]["summary"]
    assert [row["site"] for row in rows if row["title"].startswith("Christmas")] == ["Work and Income", "StudyLink"]
    assert min(row["published"] for row in rows) >= "2026-07-03" == data["meta"]["since"]

    # The yearly archives, oldest first at the source, with one notice listed at two addresses.
    code, data = ask("news", "--site", "studylink", "--since", "2025-01-01")
    rows = data["results"]
    assert len(rows) == 22 and data["meta"]["oldest_read"] == {"StudyLink": "2025-01-24"}
    april, = [row for row in rows if row["title"] == "Changes to payments from 1 April 2026"]
    assert april["url"].endswith("april-2026.html") and april["also_listed_at"][0].endswith("april-2025.html")
    assert any("nothing can be said about earlier dates" in note for note in data["meta"]["notes"])
    assert any("proposed" in note for note in data["meta"]["notes"])

    code, data = ask("news", "--since", "2026-01-01", "--site", "studylink", "--search", "HARDSHIP")
    assert [row["url"] for row in data["results"]] == [HARDSHIP]
    # A quiet spell and a search without a match are real answers.
    for args in (["--since", "2026-12-25"], ["--search", "zebra"]):
        code, data = ask("news", *args)
        assert code == 0 and data["results"] == [] and not data["meta"]["partial"]


def check_partial() -> None:
    # Only an older archive is readable at the turn of the year.
    hollow = PAGES[WI].replace("news-articles__article", "none").replace("?start=10", "/2026")
    older = PAGES[WI2].replace(" 2026", " 2025")
    gap = {WI: hollow, WI + "/2026": None, WI + "/2025": older}
    code, data = ask("news", "--site", "work-and-income", "--since", "2026-07-06", pages=gap)
    assert code == 6 and "2026-07-06" in data["error"]["message"]
    # A new item appears in January, but the previous year's archive link is still missing.
    january = """<html><body><main><a href="/about-work-and-income/news/2025">2025</a>
        <li class="news-articles__article"><h2><a href="/about-work-and-income/news/new">Update</a></h2>
        <div class="dateformat">1 January 2027</div></li></main></body></html>"""
    code, data = ask("news", "--site", "work-and-income", "--since", "2026-07-06",
                     on=date(2027, 1, 2), pages={WI: january, WI + "/2025": older})
    assert code == 0 and data["meta"]["partial"] and "2026" in data["meta"]["skipped"][0]["record"]
    unlinked = january.replace("/news/2025", "/missing")
    assert ask("news", "--site", "work-and-income", "--since", "2026-07-06", "--search", "Christmas",
               on=date(2027, 1, 2), pages={WI: unlinked})[0] == 6
    assert ask("news", "--site", "studylink", "--since", "2025-01-01", "--search", "zebra",
               pages={SL: PAGES[SL].replace("index-2025", "missing"), SL2026: PAGES[SL2026].replace("index-2025", "missing")})[0] == 6
    assert ask("news", "--site", "studylink", "--search", "Easter", "--since", "2026-01-01",
               pages={SL2026: None})[0] != 0
    assert ask("news", "--search", "zebra", pages={WI: None})[0] == 5
    with patch.object(winews, "MAX_PAGES", 1):
        assert ask("news", "--site", "work-and-income", "--since", "2026-01-01")[1]["meta"]["partial"]
        assert ask("news", "--site", "work-and-income", "--since", "2026-01-01", "--search", "zebra")[0] == 6

    missing = PAGES[SL].replace("index-2026", "missing")
    assert ask("news", "--site", "studylink", "--since", "2026-01-01", "--search", "Easter", pages={SL: missing})[0] == 6
    challenge = '<html><head><script>window["bobcmn"] = "1"</script></head><body></body></html>'
    assert ask("news", "--site", "studylink", pages={SL: challenge})[0] == 4
    assert ask("notice", HARDSHIP, pages={HARDSHIP: challenge})[0] == 4

    # One site down: the other still answers, and the gap is named. Both down is a failure.
    code, data = ask("news", pages={SL: None})
    assert code == 0 and data["meta"]["partial"] and {row["site"] for row in data["results"]} == {"Work and Income"}
    assert "StudyLink" in data["meta"]["skipped"][0]["record"]
    assert ask("news", pages={SL: None, WI: None})[0] == 5 and ask("news", "--site", "studylink", pages={SL: None})[0] == 5
    for page in (SL2025, WI2):
        code, data = ask("news", "--since", "2025-01-01", pages={page: None})
        assert code == 0 and data["meta"]["partial"] and data["results"]
        assert any("could not be read all the way back" in note for note in data["meta"]["notes"])
    # A list with nothing on it yet, as in early January, does not cost the archives it links to.
    for site, page, archive in (("studylink", SL, SL2026), ("work-and-income", WI, WI2)):
        hollow = PAGES[page].replace('class="listing', 'class="none').replace("news-articles__article", "none")
        code, data = ask("news", "--site", site, "--since", "2026-01-01", pages={page: hollow, WI + "/2025": None})
        assert code == 0 and data["results"] and data["meta"]["partial"], (site, data)
        assert page in [bad["source_url"] for bad in data["meta"]["skipped"]]
        assert ask("news", "--site", site, "--since", "2026-01-01", pages={page: hollow, archive: None, WI + "/2025": None})[0] in (5, 6)
    # One archive that fails does not cost the older one.
    code, data = ask("news", "--site", "studylink", "--since", "2025-01-01", pages={SL2026: None})
    assert code == 0 and data["meta"]["partial"] and data["meta"]["oldest_read"] == {"StudyLink": "2025-01-24"}
    odd = PAGES[SL2026].replace("9 March 2026", "soon")
    code, data = ask("news", "--site", "studylink", "--since", "2026-01-01", pages={SL2026: odd})
    assert code == 0 and len(data["results"]) == 11 and "Easter" in data["meta"]["skipped"][0]["record"]
    assert ask("news", "--site", "studylink", pages={SL: PAGES[SL].replace("index-20", "list-20")})[0] == 6


def check_notice() -> None:
    row, = ask("notice", HARDSHIP)[1]["results"]
    assert row["published"] == "2026-05-14" and row["page_updated"] == "2026-10-06" and row["title"].startswith("Proposed")
    text = "\n".join(line for section in row["sections"] for line in section["text"])
    # The update that overturns the title comes with the notice, and the browser warning does not.
    assert "These changes are no longer proposed." in text and "Android" not in text and "- they cannot reasonably" in text
    assert "Who would need to do the test" in [section["heading"] for section in row["sections"]]
    link, = row["links"]
    assert link["text"] == "Read the Government's announcement" and link["url"].endswith("/improvements-made-welfare-system")

    code, data = ask("notice", MEDICAL + "#top")
    row, = data["results"]
    assert row["site"] == "Work and Income" and row["published"] == "2026-11-04" and row["page_updated"] == "2026-11-06"
    assert any("after it was published" in note for note in data["meta"]["notes"])
    for bad in ("renewing", WI, SL, MEDICAL.replace("https", "http"), "https://studylink.govt.nz.example/about-studylink/news/a.html",
                SL.replace("news/index", "contact/index")):
        assert ask("notice", bad)[0] == 2, bad
    for page in (PAGES[HARDSHIP].replace('class="date"', ""), PAGES[HARDSHIP].replace("DC.Date.modified", "x")):
        assert ask("notice", HARDSHIP, pages={HARDSHIP: page})[0] == 6


def check_fixture() -> None:
    check_news()
    check_partial()
    check_notice()
    for bad in (["news", "--since", "July"], ["news", "--since", "2027-02-01"], ["news", "--site", "ird"], ["news", "--search", ""], []):
        assert ask(*bad)[0] == 2, bad
    failures(cli, "news")
    failures(cli, "notice", HARDSHIP)


def main() -> int:
    check_fixture()
    print("[PASS] fixture: both sites, archives, one notice, partial answers and failures")

    def recent(data):
        sites = {row["site"] for row in data["results"]}
        assert sites and all(row["published"] >= "2026-07-01" for row in data["results"])
        for missing in {"Work and Income", "StudyLink"} - sites:
            assert data["meta"]["partial"] and any(missing in gap.get("site", gap["record"]) for gap in data["meta"]["skipped"])

    ok = live(cli, "news since July 2026", ["news", "--since", "2026-07-01"], recent)
    ok &= live(cli, "one StudyLink notice", ["notice", HARDSHIP], lambda data: [data["results"][0]["sections"][1]])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
