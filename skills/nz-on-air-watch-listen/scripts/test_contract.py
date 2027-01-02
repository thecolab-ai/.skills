#!/usr/bin/env python3
"""Offline checks on trimmed pages from © NZ On Air."""
from testkit import ask, contract, fixture, outages, webpage

import cli

FRONT, LAST, GAMES = fixture("front.html"), fixture("documentary_7.html"), fixture("games.html")
BASE = cli.INDEX + "category/"
PAGES = {cli.INDEX: FRONT, BASE + "documentary/?p=7": LAST, BASE + "games/?p=1": GAMES}


def front_page() -> None:
    data = ask(PAGES, "latest")
    top = data["results"][0]
    assert top["title"] == "The Gender Agenda 3" and top["service"] == "YouTube"
    assert top["listed_date"] == "2026-12-03" == data["meta"]["latest_data"]  # not the datetime attribute
    assert top["categories"] == ["Latest", "Documentary"]  # listed in both, returned once
    assert [r["category"] for r in ask(PAGES, "categories")["results"]] == ["Documentary", "Factual", "Games"]
    assert cli.genres(webpage.tree(FRONT))["Factual"] == "information"


def category_pages() -> None:
    data = ask(PAGES, "category", "document", "--page", "7")
    assert data["meta"]["pages"] == 7 and data["meta"]["next_page"] is None and not data["meta"]["partial"]
    assert data["results"][2]["title"] == "No Māori Allowed" and data["results"][1]["service"] is None
    kupu, = ask(PAGES, "category", "games")["results"]
    assert [a["label"] for a in kupu["also_on"]] == ["App Store", "Google Play"] and kupu["host"] == "arcticarcade.net"
    # The site answers a page past the end with its last page.
    ask({**PAGES, BASE + "documentary/?p=8": LAST}, "category", "Documentary", "--page", "8", code=2)
    ask(PAGES, "category", "Opera", code=2)
    ask(PAGES, "category", "Games", "--page", "0", code=2)


def searching() -> None:
    assert ask(PAGES, "find", "KUPU", "--category", "games")["results"][0]["title"] == "Kupu"
    none = ask(PAGES, "find", "no such title", "--category", "games")
    assert none["results"] == [] and none["meta"]["pages_read"] == 1 and "No readable title" in none["meta"]["note"]
    one = LAST.replace("<strong>7</strong> of <strong>7", "<strong>1</strong> of <strong>2")
    two = LAST.replace("<strong>7</strong> of <strong>7", "<strong>2</strong> of <strong>2").replace("No Māori Allowed", "Kupu")
    every = {**PAGES, BASE + "documentary/?p=1": one, BASE + "documentary/?p=2": two,
             BASE + "information/?p=1": GAMES}
    data = ask(every, "find", "maori")
    assert data["meta"]["pages_read"] == 4 and [r["title"] for r in data["results"]] == ["No Māori Allowed"]
    assert data["results"][0]["categories"] == ["Documentary"]
    ask({**every, BASE + "documentary/?p=2": webpage.nzfetch.Blocked("HTTP 403")}, "find", "maori", code=4)
    ask(PAGES, "find", "?!", code=2)


def odd_records() -> None:
    for broken in (GAMES.replace(webpage.tree(GAMES).one("a", "tile__link")["href"], ""), GAMES.replace("15 Sep 2026", "soon")):
        ask({**PAGES, BASE + "games/?p=1": broken}, "find", "Kupu", "--category", "games", code=6)
    bad = LAST.replace("3 Nov 2022", "soon")
    data = ask({**PAGES, BASE + "documentary/?p=7": bad}, "category", "documentary", "--page", "7")
    assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 2 and "Power Of Emotion" in data["meta"]["skipped"][0]
    ask({**PAGES, BASE + "games/?p=1": GAMES.replace("15 Sep 2026", "soon")}, "category", "games", code=6)
    ask({**PAGES, BASE + "games/?p=1": GAMES.replace('class="tile"', 'class="card"')}, "category", "games", code=6)
    # One unreadable card, the only one in its section, does not cost the rest of the front page.
    assert ask(FRONT.replace("15 Sep 2026", "soon"), "latest")["meta"]["partial"]
    wrapped = cli.link("//aus01.safelinks.protection.outlook.com/?url=https%3A%2F%2Fwww.tvnz.co.nz%2Fx&data=who")
    assert wrapped["service"] == "TVNZ+" and wrapped["url"].endswith("//www.tvnz.co.nz/x")


if __name__ == "__main__":
    contract()
    front_page()
    category_pages()
    searching()
    odd_records()
    outages("latest")
    print("[PASS] front page, categories, paging, search, odd records and outages")
