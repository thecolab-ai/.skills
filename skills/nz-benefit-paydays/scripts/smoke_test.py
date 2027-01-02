#!/usr/bin/env python3
"""Offline checks on saved pages, then two live requests."""
from __future__ import annotations

import re
from datetime import date
from unittest.mock import patch

import cli
import runtime
import winews
from check_tools import FIXTURES, failures, invoke, live


def saved(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_text(encoding="utf-8")


SUPER, CALENDAR = cli.msd.SITE + cli.PAYMENTS["nz-super"], saved("fortnightly")
VETERANS = cli.msd.SITE + cli.PAYMENTS["veterans-pension"]
CHRISTMAS = winews.NEWS + "/christmas-and-new-year-pay-dates-and-office-hours-for-2026"
BIRTHDAY = winews.NEWS + "/kings-birthday"
PAGES = {cli.MAP_URL: CALENDAR, SUPER: saved("nz-super"), VETERANS: saved("nz-super"), winews.NEWS: saved("news-1"),
         winews.NEWS + "?start=10": saved("news-2"), CHRISTMAS: saved("christmas"), BIRTHDAY: saved("kings-birthday"),
         winews.NEWS + "/labour-weekend-payments-and-office-closures": saved("labour-weekend"),
         winews.NEWS + "/2026-easter-payments-and-office-closures": saved("easter"),
         winews.NEWS + "/2026-waitangi-day-payments-and-closures": saved("waitangi"),
         # These two are not saved in full. Any page with no pay day that moves will do for them.
         winews.NEWS + "/matariki-payments-and-office-closures": saved("waitangi"),
         winews.NEWS + "/2026-anzac-day-payments-and-office-closures": saved("waitangi"),
         winews.NEWS + "/2025": re.sub(r"start=\d+", "start=0", saved("news-2")).replace(" 2026", " 2025")}


def ask(*args, on: date = date(2026, 12, 30), **changed: str | None):
    """Answer from the saved pages as on a given day. ``None`` makes a page fail."""
    pages = {**PAGES, **{globals().get(name, name): page for name, page in changed.items()}}

    def reply(url, **_options):
        if pages.get(url) is None:
            raise runtime.nzfetch.FetchError("timed out")
        return pages[url].encode(), "text/html", url

    with patch.object(runtime.nzfetch, "fetch_bytes", side_effect=reply), patch.object(cli, "today", return_value=on):
        return invoke(cli, *args)


def dates(data: dict) -> list[tuple]:
    return [(row["regular_payday"], row["published_new_payday"]) for row in data["results"]]


def check_next() -> None:
    # 29 December was paid on 25 December, so on 27 December it is not still to come.
    code, data = ask("next", on=date(2026, 12, 27))
    assert code == 0 and dates(data) == [("2027-01-12", None), ("2027-01-26", None), ("2027-02-09", None)]
    assert not data["meta"]["partial"] and any("2026-12-29 was already paid early" in note for note in data["meta"]["notes"])
    assert dates(ask("next")[1])[0] == ("2027-01-12", None)
    assert dates(ask("next", on=date(2026, 12, 25))[1])[0] == ("2026-12-29", "2026-12-25")
    assert dates(ask("next", on=date(2026, 5, 30))[1])[0] == ("2026-06-02", "2026-05-30")

    code, data = ask("next", "--count", "30", "--payment", "veterans-pension")
    assert len(data["results"]) == 26 and data["meta"]["partial"] and data["results"][-1]["regular_payday"] == "2027-12-28"
    code, data = ask("next", on=date(2027, 12, 29))
    assert code == 0 and data["results"] == [] and data["meta"]["partial"]

    # A listing with nothing on it yet, as in early January, does not hide the notices on the pages it links to.
    hollow = {winews.NEWS: PAGES[winews.NEWS].replace("news-articles__article", "none"), winews.NEWS + "?start=10": PAGES[winews.NEWS]}
    code, data = ask("next", on=date(2026, 12, 25), **hollow)
    assert code == 0 and dates(data)[0] == ("2026-12-29", "2026-12-25") and data["meta"]["partial"]

    gap = {winews.NEWS: hollow[winews.NEWS].replace("?start=10", "/2026"), winews.NEWS + "/2026": None}
    for cmd in ("next", "calendar"):
        code, data = ask(cmd, on=date(2027, 1, 2), **gap)
        assert code == 0 and data["results"] and data["meta"]["partial"]
        assert data["meta"]["holiday_notices_checked"] is False
    assert ask("changes", on=date(2027, 1, 2), **gap)[0] == 6
    assert ask("changes", **{CHRISTMAS: None})[0] != 0
    # A new item appears in January, but the previous year's archive link is still missing.
    january = """<html><body><main><a href="/about-work-and-income/news/2025">2025</a>
        <li class="news-articles__article"><h2><a href="/about-work-and-income/news/new">Update</a></h2>
        <div class="dateformat">1 January 2027</div></li></main></body></html>"""
    assert ask("next", on=date(2027, 1, 2), **{winews.NEWS: january})[1]["meta"]["holiday_notices_checked"] is False
    assert ask("changes", on=date(2027, 1, 2), **{winews.NEWS: january})[0] == 6
    unlinked = january.replace("/news/2025", "/missing")
    assert ask("next", on=date(2027, 1, 2), **{winews.NEWS: unlinked})[1]["meta"]["holiday_notices_checked"] is False
    with patch.object(winews, "MAX_PAGES", 1):
        assert ask("calendar", "--year", "2026")[1]["meta"]["holiday_notices_checked"] is False
    assert ask("next")[1]["meta"]["holiday_notices_checked"] is True

    # Without the notices the dates still stand, but the answer says what is missing.
    for broken in ({winews.NEWS: None}, {CHRISTMAS: None}, {CHRISTMAS: saved("christmas").replace("Tuesday 29", "Sunday 29")}):
        code, data = ask("next", **broken)
        assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped"], broken.keys()
        assert data["meta"]["holiday_notices_checked"] is False


def check_calendar() -> None:
    code, data = ask("calendar")
    moved = [pair for pair in dates(data) if pair[1]]
    assert len(data["results"]) == 26 and moved == [("2026-04-07", "2026-04-03"), ("2026-06-02", "2026-05-30"),
                                                    ("2026-12-29", "2026-12-25")]
    assert not data["meta"]["partial"]
    row = data["results"][0]
    assert row["regular_payday"] == "2026-01-13" and row["weekday"] == "Tuesday" and row["calendar_source"] == SUPER

    code, data = ask("calendar", "--year", "2024")
    assert len(data["results"]) == 27 and data["meta"]["holiday_notices_checked"] is False
    assert any("Regular dates only" in note for note in data["meta"]["notes"])
    assert ask("calendar", "--year", "2027")[1]["results"][0]["calendar_source"] == cli.MAP_URL
    assert ask("calendar", "--year", "2040")[0] == 2

    # A year that does not add up is refused by itself. The other years still answer.
    odd = {cli.MAP_URL: CALENDAR.replace("January 12 + 26", "January 12 + 27")}
    assert ask("calendar", "--year", "2027", **odd)[0] == 6 and ask("calendar", "--year", "2024", **odd)[0] == 0
    code, data = ask("next", **odd)
    assert code == 6 and "2027" in data["error"]["message"]
    # The two calendars disagree.
    code, data = ask("calendar", **{SUPER: SUPER_PAGE.replace("Tuesday 13", "Tuesday 6", 1)})
    assert data["meta"]["partial"] and any("do not list the same dates" in note for note in data["meta"]["notes"])

    # One line in a new wording does not cost every date: the other calendar has them, and the line is named.
    code, data = ask("calendar", **{SUPER: SUPER_PAGE.replace("Tuesday 7 (paid early on 3 April due to Easter Monday)",
                                                              "Friday 3 (for Tuesday 7)")})
    assert code == 0 and len(data["results"]) == 26 and data["results"][0]["calendar_source"] == cli.MAP_URL
    assert data["meta"]["partial"] and data["meta"]["skipped"][0]["record"] == "April 2026: Friday 3 (for Tuesday 7)"
    assert ("2026-04-07", "2026-04-03") in dates(data)  # from the Easter notice

    # Two notices about one pay day: the newer one counts.
    def told(new: str, url: str) -> tuple[dict, dict]:
        return {"source_url": url, "page_updated": "2026-12-20",
                "moved": [{"regular_payday": "2026-12-29", "published_new_payday": new}]}, {}

    with patch.object(cli, "notices", return_value=([told("2026-12-24", "https://new"), told("2026-12-25", "https://old")], [], True)):
        row = ask("calendar")[1]["results"][-1]
    assert (row["published_new_payday"], row["change_source"]) == ("2026-12-24", "https://new")


SUPER_PAGE = PAGES[SUPER]


def check_changes() -> None:
    code, data = ask("changes")
    row, = data["results"]
    assert row["moved"] == [{"regular_payday": "2026-12-29", "published_new_payday": "2026-12-25"},
                            {"regular_payday": "2027-01-05", "published_new_payday": "2027-01-01"}]
    assert row["not_moved"] == ["2026-12-30", "2026-12-31", "2027-01-06", "2027-01-07"]
    assert "- Monday 28 December, Boxing Day (observed)" in row["closures_text"]
    assert any("before 12pm on Thursday 31 December 2026" in line for line in row["declare_income_text"])

    # Nothing ahead is a real answer.
    code, data = ask("changes", on=date(2027, 3, 1))
    assert code == 0 and data["results"] == [] and not data["meta"]["partial"] and data["meta"]["notes"]

    code, data = ask("changes", "--all")
    rows = {row["source_url"]: row for row in data["results"]}
    assert len(rows) == 7 and rows[BIRTHDAY]["moved"] == [{"regular_payday": "2026-06-02", "published_new_payday": "2026-05-30"}]
    assert rows[winews.NEWS + "/2026-waitangi-day-payments-and-closures"]["says_no_change"]
    labour = rows[winews.NEWS + "/labour-weekend-payments-and-office-closures"]
    assert labour["moved"] == [{"regular_payday": "2026-10-27", "published_new_payday": "2026-10-24"}]
    assert labour["closures_text"] and labour["declare_income_text"]

    # An archive page that fails, and a notice reworded past recognition, are both named.
    code, data = ask("changes", "--all", **{winews.NEWS + "/2025": None})
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 7
    code, data = ask("changes", **{CHRISTMAS: saved("christmas").replace("Friday 25 December</", "Christmas Day</")})
    assert data["meta"]["partial"] and data["meta"]["skipped"] and data["results"][0]["payment_dates_text"]


def check_fixture() -> None:
    check_next()
    check_calendar()
    check_changes()
    for bad in (["next", "--count", "0"], ["next", "--payment", "jobseeker"], ["calendar", "--year", "next"], ["pay"]):
        assert ask(*bad)[0] == 2, bad
    for page in (SUPER_PAGE.replace("payment dates</h2>", "dates</h2>"), SUPER_PAGE.replace("</html>", "")):
        assert ask("next", **{SUPER: page})[0] == 6
    assert ask("next", **{cli.MAP_URL: CALENDAR.replace("fortnightly paydays in", "pay days in")})[0] == 6
    failures(cli, "next")
    failures(cli, "changes")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: paydays, holiday moves, partial answers and failures")

    def ahead(data):
        assert data["results"][0]["regular_payday"] >= "2027-01-12"
        if not data["meta"]["holiday_notices_checked"]:
            assert data["meta"]["partial"] and data["meta"]["skipped"]
            assert any("holiday notices" in note.lower() for note in data["meta"]["notes"])

    ok = live(cli, "next paydays", ["next"], ahead)
    ok &= live(cli, "2027 calendar", ["calendar", "--year", "2027"], lambda data: [data["results"][25]])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
