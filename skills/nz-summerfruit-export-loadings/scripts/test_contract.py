#!/usr/bin/env python3
"""Contract and parser checks without network access."""
import json
from datetime import date

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

PAGE = cli.PAGE
OLD = PAGE + "/market-data-8"
CURRENT, LAST = fixture("current.html").decode(), fixture("season-2025-26.html").decode()
REPLIES = {PAGE: CURRENT, OLD: LAST}
NOW = date(2026, 12, 30)


def ask(*args, page=CURRENT, **kw):
    return invoke(*args, replies={**REPLIES, PAGE: page}, today=NOW, **kw)


def check_fixture() -> None:
    data = ask("loadings")
    assert data["meta"]["latest_data"] == "2026-12-27" and data["meta"]["unit"] == "kg" and "warnings" not in data
    assert [r["fruit"] for r in data["results"]] == cli.FRUIT
    assert data["results"][0] == {"fruit": "Cherries", "season": "2026-27", "week_ending": "2026-12-27",
                                  "loaded_this_week_kg": 325329, "season_to_date_kg": 635635,
                                  "previous_season_to_date_kg": 250856, "published_change_kg": 384779,
                                  "previous_season": "2025-26"}
    assert ask("loadings", "--fruit", "plum")["results"][0]["published_change_kg"] == -1150
    places = ask("destinations", "--fruit", "cherry")
    assert places["meta"]["destinations_listed"] == 19 and places["meta"]["blank_destinations_hidden"] == 5
    assert {r["destination"]: r["loaded_season_to_date_kg"]["Cherries"] for r in places["results"]}["Taiwan"] == 251050
    assert len(ask("destinations", "--all")["results"]) == 19
    blank = ask("destinations", "--destination", "Australia")["results"]
    assert blank[0]["loaded_season_to_date_kg"]["Cherries"] is None  # blank is not zero


def check_seasons() -> None:
    assert [r["season"] for r in ask("seasons")["results"]] == ["2026-27", "2025-26"]
    old = ask("loadings", "--season", "2025-26")
    assert old["meta"]["source_url"] == OLD and old["results"][0]["loaded_this_week_kg"] == 0  # a published zero stays
    assert old["results"][0]["previous_season"] == "2024-25" and "warnings" not in old
    # The source's own peach total does not match its rows. Say so, and only when peaches were asked for.
    assert "80,289" in ask("destinations", "--season", "2025/26", "--fruit", "peaches")["warnings"][0]
    assert "warnings" not in ask("destinations", "--season", "2025-26", "--fruit", "cherries")
    for season in ("2019-20", "2025-27", "last"):
        ask("loadings", "--season", season, expected=2)


def check_odd_pages() -> None:
    odd = ask("loadings", page=CURRENT.replace("325,329", "tbc"))
    assert odd["results"][0]["loaded_this_week_kg"] is None and odd["results"][0]["season_to_date_kg"] == 635635
    assert odd["meta"]["partial"] and odd["meta"]["skipped"] == 1 and len(odd["results"]) == 5
    assert "partial" not in ask("loadings", "--fruit", "plums", page=CURRENT.replace("325,329", "tbc"))["meta"]
    assert "PARTIAL" in ask("loadings", page=CURRENT.replace("325,329", "tbc"), text=True)
    start = CURRENT
    for figure in ("14,341", "130,782", "29,489", "21,094", "9,792", "5,720", "251,050", "14,599", "109,013", "15,880", "6,652",
                   "19,775", "3,855", "3,593", "635,635"):
        start = start.replace(figure, "&nbsp;")
    empty = ask("destinations", "--fruit", "cherries", page=start)
    assert empty["results"] == [] and "no loadings" in empty["meta"]["note"]
    stale = invoke("loadings", replies=REPLIES, today=date(2027, 7, 1))
    assert "days old" in stale["warnings"][0]
    for old, new in (("(kgs)", "(tonnes)"), ("27/12/26", "next week"), ("Loaded YTD", "Loaded"), ("2025-26 YTD", "Last"),
                     ("Export sales", "Sales")):
        ask("loadings", page=CURRENT.replace(old, new), expected=6)
    ask("loadings", page=CURRENT[:3000], expected=6)


def check_input() -> None:
    for args in (("loadings", "--fruit", "kiwifruit"), ("loadings", "--fruit", ""), ("destinations", "--destination", "Germany"),
                 ("destinations", "--page", "2"), ("nothing",), ()):
        ask(*args, expected=2)
    check_failures(PAGE, "loadings")


def check_all() -> None:
    for check in (check_fixture, check_seasons, check_odd_pages, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    assert base.plain("Taiwan ") == "taiwan"
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
