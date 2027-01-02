#!/usr/bin/env python3
"""Contract and parser checks without network access, on NCSC's real cards and one real alert."""
import json
from datetime import date

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

cli.PAUSE = 0
ONE, NINE, TEN = (fixture(f"page-{n}.html").decode() for n in (1, 9, 10))
TEAMS = "https://www.ncsc.govt.nz/alerts/threat-actors-exploiting-microsoft-teams-to-gain-access-to-sharepoint-and-onedrive-data/"
SECOND = cli.LIST + "?start=12"
# the first page, then the real ninth page in the second's place, then the empty page the site links last
SITE = {cli.LIST: ONE, SECOND: NINE.replace("?start=108", "?start=24").replace("?start=84", "?start=0").replace("?start=72", "?start=0").replace("?start=60", "?start=0")
        .replace("?start=96", "?start=12"), cli.LIST + "?start=24": TEN.replace("?start=108", "?start=24").replace("?start=96", "?start=12").replace("?start=84", "?start=0")
        .replace("?start=72", "?start=0").replace("?start=60", "?start=0")}


def ask(*args, change=None, today=date(2026, 12, 30), **kw):
    return invoke("alerts", *args, replies={**SITE, **(change or {})}, today=today, **kw)


def swap(old, new, page=ONE):
    assert old in page, old
    return page.replace(old, new, 1)


def check_list() -> None:
    newest = ask()
    assert len(newest["results"]) == 12 and newest["asked"] == [cli.LIST, SECOND] and newest["meta"]["more_available"] is True
    assert newest["results"][0] == {"title": "Threat actors exploiting Microsoft Teams to gain access to SharePoint and OneDrive data", "published": "2026-12-21",
                                    "category": "Vulnerability alerts", "url": TEAMS}
    assert newest["results"][11]["title"].startswith("Cyber risks of Democratic People's Republic") or "Joint agency advisories" in {r["category"] for r in newest["results"]}
    assert newest["meta"]["latest_data"] == "2026-12-21" and "partial" not in newest["meta"]
    whole = ask("--limit", "200")
    assert len(whole["results"]) == 22 and whole["results"][-1]["published"] == "2022-02-18" and whole["meta"]["more_available"] is False
    assert "partial" not in whole["meta"] and "warnings" not in whole["meta"]  # the empty last page is the end, not a fault
    assert [r["published"] for r in ask("--since", "2026-12-11")["results"]] == ["2026-12-21", "2026-12-17", "2026-12-11"]
    assert ask("--since", "2026-12-11")["asked"] == [cli.LIST]


def check_search() -> None:
    assert ask("--query", "microsoft TEAMS")["results"][0]["url"] == TEAMS
    assert "Cisco" in ask("--query", "CVE-2026-131524")["results"][0]["title"]
    assert ask("--query", "php")["results"][0]["title"].startswith("UPDATED: CVE-2026-109618")
    none = ask("--query", "zoom")
    assert none["results"] == [] and "No match in 22 alerts published from 2022-02-18 to 2026-12-21. Only titles" in none["meta"]["note"]
    joint = ask("--category", "joint")["results"]
    assert joint and {r["category"] for r in joint} == {"Joint agency advisories"}
    quiet = ask("--since", "2026-12-25")
    assert quiet["results"] == [] and "partial" not in quiet["meta"]


def check_faults() -> None:
    undated = ask(change={cli.LIST: swap("17 December 2026", "soon")})
    assert undated["meta"]["partial"] and undated["meta"]["skipped"] == 1 and "CVE-2026-131524" in undated["meta"]["warnings"][0] and len(undated["results"]) == 12
    cut = ask("--query", "zoom", change={SECOND: base.nzfetch.Blocked("HTTP 403")})
    assert cut["results"] == [] and cut["meta"]["partial"] and "Older alerts were not read" in cut["meta"]["warnings"][0] and "12 alerts" in cut["meta"]["note"]
    hollow = ask("--query", "zoom", change={SECOND: TEN.replace("?start=60", "?start=0")})  # empty, though later pages are linked
    assert hollow["meta"]["partial"]
    alone = ask("--query", "zoom", change={cli.LIST: ONE[:ONE.index("<nav")] + "</nav></body></html>"})
    assert alone["meta"]["partial"] and "links to older alerts are missing" in alone["meta"]["warnings"][0]
    assert "days old" in ask(today=date(2027, 6, 1))["meta"]["warnings"][0]
    ask(change={cli.LIST: TEN}, expected=6)


def check_alert() -> None:
    page = fixture("alert.html").decode()

    def one(name=TEAMS, body=page, **kw):
        return invoke("alert", name, replies={TEAMS: body}, **kw)
    row = one()["results"][0]
    assert row["published"] == "2026-12-21T15:00+13:00" and row["published_as_shown"] == "3:00PM, 21 December 2026" and row["tlp"] == "Clear"
    assert row["title"].startswith("Threat actors") and row["summary"].startswith("The National Cyber Security Centre (NCSC) is receiving")
    assert one("/alerts/" + TEAMS.split("/")[-2])["results"][0]["url"] == TEAMS
    assert one(body=page.replace("3:00PM, 21 December", "12:00AM, 21 July"))["results"][0]["published"] == "2026-07-21"
    assert one(body=page.replace("3:00PM, 21 December", "3:00PM, 21 July"))["results"][0]["published"] == "2026-07-21T15:00+12:00"
    assert one(body=page.replace("content__detail--tlp-rating", "x"))["meta"]["warnings"] == ["The page shows no TLP marking"]
    one(body=page.replace("advisory-page-title", "x"), expected=6)
    for bad in ("https://example.com/alerts/x", "../search", "https://www.ncsc.govt.nz/alerts/"):
        one(bad, expected=2)
    check_failures(TEAMS, "alert", TEAMS)


def check_input() -> None:
    for args in (("--limit", "0"), ("--limit", "many"), ("--since", "last week"), ("--since", "2027-01-01"), ("--query", "--"), ("--category", "weather")):
        ask(*args, expected=2)
    invoke(replies={}, expected=2)
    check_failures(cli.LIST, "alerts")


def check_regression() -> None:
    cut = SITE[SECOND].split("<nav")[0] + "</body></html>"
    assert ask("--limit", "200", change={SECOND: cut})["meta"]["partial"]
    assert ask("--limit", "200", change={SECOND: ONE})["meta"]["partial"]
    broken = swap('href="' + TEAMS.removeprefix("https://www.ncsc.govt.nz") + '"', "")
    assert ask(change={cli.LIST: broken})["meta"]["partial"]
    undated = ONE.replace("card__date", "x")
    older = ask(change={cli.LIST: undated})
    assert older["meta"]["latest_data"] == older["results"][0]["published"]
    uncategorised = swap("card__category", "x")
    assert ask("--category", "joint", change={cli.LIST: uncategorised})["meta"]["partial"]
    ask("--category", "scam", change={SECOND: base.nzfetch.Blocked("HTTP 403")}, expected=4)
    bad_time = fixture("alert.html").decode().replace("3:00PM", "3:65PM")
    answer = invoke("alert", TEAMS, replies={TEAMS: bad_time})
    assert answer["results"][0]["published"] == "2026-12-21" and answer["meta"]["warnings"]


def check_all() -> None:
    check_regression()
    for check in (check_list, check_search, check_faults, check_alert, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
