#!/usr/bin/env python3
"""Offline checks of nz-online-casino-register against trimmed copies of DIA's two pages."""
import json

import cli
from contract_test import audit_skill
from harness import SKILL, ask, bad, check_outages, fixture, good


def check_fixtures() -> None:
    pages = {cli.PLAYERS: fixture("players.html"), cli.PROVIDERS: fixture("providers.html")}
    every = good(["list"], pages)
    meta = every["meta"]
    assert len(every["results"]) == meta["listed_total"] == 12 and meta["latest_data"] == "2026-12" and not meta["partial"]
    status = meta["status_on_page"]
    assert status["licence_heading"] == "Casinos are not yet licensed"
    assert status["licence_text"][1] == "have not yet been granted a licence by the New Zealand Government"
    assert "From 1 December 2026" in status["other_casinos"][0]
    # Addresses are plain host names, never links to follow.
    assert "http" not in json.dumps(every["results"]) and every["results"][8]["app_stores"] == ["Google Play Store", "Apple App Store"]
    assert every["results"][0]["app_stores"] == [] and every["results"][0]["app_text"] == "No app available"

    for typed, name, how in ((["Skycity Casino"], "Sky City Online Casino", "part of the name"),
                             (["Stake", "casino"], "Stake", "part of the name"), (["spin", "casino"], "Spin Casino", "name"), (["SkyCity"], "Sky City Online Casino", "part of the name"),
                             (["www.luxury.casino/promo?x=1"], "Luxury Casino", "web address"), (["PlayOjo.co.nz"], "PlayOJO", "web address"),
                             (["nz.stake.com"], "Stake", "web address"), (["Black Rush"], "BlackRush", "name")):
        found = good(["casino", *typed], pages)["results"]
        assert [(item["name"], item["match"]) for item in found] == [(name, how)], (typed, found)
    listed = every["results"][-1]["website_host"]
    assert cli.host("https://www." + listed + ":443/page?x=1") == cli.host(listed.upper() + "/") == listed and cli.host("Stake") is None
    # A look-alike address is not a match, and an unlisted name is an empty answer with DIA's own words.
    for typed in ("jackpotcity.com", "stake.com.example.org", "notstake.com", "Example Palace"):
        none = good(["casino", typed], pages)
        assert none["results"] == [] and none["meta"]["matches"] == 0 and none["meta"]["status_on_page"]["other_casinos"]
    assert len(good(["casino", "casino"], pages)["results"]) == 7
    code, text = ask(["casino", "Example Palace"], pages, text=True)
    assert code == 0 and "matches none of the 12" in text and "must stop letting people" in text
    code, text = ask(["casino", "Stake"], pages, text=True)
    assert "Casinos are not yet licensed" in text and "not guaranteed to get a licence" in text

    dates = good(["timeline"], pages)
    assert dates["meta"]["latest_data"] == "2026-11-10" and dates["results"][0]["when"] == "1 May 2026" and len(dates["results"]) == 8
    firms = good(["companies"], pages)
    assert len(firms["results"]) == 11 and "right to apply" not in firms["results"][0]["company"]
    assert firms["results"][0]["note"] == "right to apply for 3 licences" and "11 entities" in firms["meta"]["meaning"]

    # When licences start, the page will change. That must be an error, not an old answer.
    page = pages[cli.PLAYERS]
    for old, new in (("Casinos are not yet licensed", "Licensed online casinos"), ("Online casinos staying in NZ", "Register"),
                     ("Online casino name", "Licence holder")):
        assert old in page
        bad(["casino", "Stake"], {cli.PLAYERS: page.replace(old, new)}, 6)
    bad(["list"], {cli.PLAYERS: page.replace("not yet licensed", "licensed")}, 6, "public register", cli.PLAYERS)
    bad(["list"], {cli.PLAYERS: page.replace("Link to app store listing", "Licence status")}, 6)
    bad(["list"], {cli.PLAYERS: page.replace("have not yet been granted", "have been granted")}, 6)
    damaged = page.replace("www.foxyspins.com", "[broken.example")
    assert good(["list"], {cli.PLAYERS: damaged})["meta"]["skipped_count"] == 1
    no_app = page.replace("<td>\n<p>No app available</p>\n</td>", "", 1)
    first = good(["list"], {cli.PLAYERS: no_app})["results"][0]
    assert first["name"] == "BlackRush" and first["app_text"] is None
    bad(["timeline"], {cli.PROVIDERS: pages[cli.PROVIDERS].replace("Online Casino Gambling Act came into force", "")}, 6)
    partial = good(["list"], {cli.PLAYERS: page.replace("<p>Foxy</p>", "<p></p>")})["meta"]
    assert partial["partial"] and partial["listed_total"] == 11 and "foxyspins" in partial["skipped"][0]["text"]
    for args in (["casino"], ["casino", "?"], ["casino", ""], ["register"]):
        bad(args, pages, 2)
    check_outages(["list"], cli.PLAYERS)
    check_outages(["timeline"], cli.PROVIDERS)
    check_outages(["companies"], cli.PROVIDERS)


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
