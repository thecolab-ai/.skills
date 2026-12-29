#!/usr/bin/env python3
"""Check address filtering and fail-closed directory handling."""
import json
from unittest import TestCase
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for args in ([], ["--zone", "nowhere"], ["--postcode", "23"], ["--name", " "],
                 ["--zone", "metro", "--name", "Testville"], ["--zone", "metro", "--postcode", "2998"],
                 ["--zone", "metro", "--locality", "Test"]):
        assert invoke(args)[0] == 2
    assert invoke(pages=[PAGE + '<a href="?page=2" REL = "nofollow next">More</a>'])[0] == 6
    for bad in ("", PAGE[:-10], PAGE.replace("Unit", "X"), PAGE.replace("metro-zone", "other-zone", 1),
                PAGE.replace("address-line2", "address-extra"), PAGE.replace("2999", ""),
                PAGE.replace("Example &amp; Sample Unit", " "), PAGE.replace("northern-zone", "removed"),
                PAGE + '<a rel="next">Next</a>', PAGE + '<a class="pager">2</a>'):
        assert invoke(pages=[bad])[0] == 6
    for error, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                        (cli.nzfetch.RateLimited("429", retry_after="120"), 4), ("", 6)):
        actual, data = invoke(["--name", "Sample"], [PAGE, error])
        assert actual == code and "north-eastern-zone" in data["meta"]["source_url"]
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "120"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import re

    page = re.sub(r'<div class="nsw-col .*?(?=<h2>)', "", PAGE, flags=re.S)
    assert invoke(pages=[page])[0] == 6
    next_zone = page.replace("zone/metro-zone", "zone/north-eastern-zone", 1)
    assert invoke(["--name", "sample"], [PAGE, next_zone])[0] == 6


def check_listings():
    card = PAGE[PAGE.index('<div class="nsw-col'):PAGE.index("<h2>Explore")]
    name = "Example &amp; Sample Unit"
    link = '<a href="https://www.facebook.com/profile.php?id=123&amp;fref=ts"> Facebook page </a>'
    other = card.replace(name, "Example Zone Headquarter ICC Only") + link
    page = PAGE.replace(card, card + other + card.replace(name, "Example office") + card.replace(name, "Depot"))
    code, data = invoke(["--zone", "“Mētro” Zone"], [page])
    assert code == 0
    unit, hq, office, depot = data["results"]
    assert [r["listing_type"] for r in data["results"]] == ["unit", "headquarters", "office", "other"]
    assert unit["facebook_url"] is None and office["facebook_url"] is None
    assert hq["facebook_url"] == "https://www.facebook.com/profile.php?id=123&fref=ts"
    capitalised = page.replace("Facebook page", "Facebook Page")
    assert invoke(pages=[capitalised])[1]["results"][1]["facebook_url"] == hq["facebook_url"]
    unsafe = page.replace("www.facebook.com", "www.facebook.com.example.org")
    data = invoke(pages=[unsafe])[1]
    assert data["results"][1]["facebook_url"] is None
    assert data["meta"]["skipped"] == ["metro Example Zone Headquarter ICC Only Facebook link"]
    south = PAGE.replace("zone/metro-zone", "zone/south-eastern-zone", 1)
    for zone in ("South Eastern Zone", "south–eastern", "SOUTH EASTERN"):
        assert invoke(["--zone", zone], [south])[0] == 0

    for broken in (other.replace("2999", "bad"), other.replace("address-line2", "changed"),
                   other.replace("Example Zone Headquarter ICC Only", " "), card):
        mixed = PAGE.replace(card, broken + card)
        code, data = invoke(pages=[mixed])
        assert code == 0 and data["results"] == [unit]
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and len(meta["skipped"]) == 1
        assert meta["skipped"][0] in meta["warning"] and "metro" in meta["skipped"][0]
        assert meta["total"] == meta["returned"] == 1
    mixed = PAGE.replace(card, card + other.replace("2999", "bad"))
    code, data = invoke(["--zone", "metro", "--name", "Headquarter"], [mixed])
    assert code == 6 and "Example Zone Headquarter" in data["error"]["message"]
    for bad in ('<h2 class="field-content no-top-highlights">Western Zone</h2>' + PAGE,
                PAGE.replace("Local SES Units</h2>", "Local SES Units</h2>Service unavailable"),
                PAGE.replace("views-col", "new-grid")):
        assert invoke(pages=[bad])[0] == 6


def check_pagination():
    for pager in ('<a href="?page=2">2</a>', '<nav class="nsw-pagination pager">2</nav>',
                  '<a href="/zones-and-units/zone/metro-zone?sort=name&amp;page=1">More</a>'):
        assert invoke(pages=[PAGE.replace("</html>", pager + "</html>")])[0] == 6
    unrelated = '<a href="/news?page=2">Older news</a>'
    assert invoke(pages=[PAGE.replace("</html>", unrelated + "</html>")])[0] == 0


def check_card_boundaries():
    card = PAGE[PAGE.index('<div class="nsw-col'):PAGE.index("<h2>Explore")]
    second = card.replace("Sample Unit", "Other Unit").replace('col-1"', 'col-2 featured" data-row="2"')
    code, data = invoke(pages=[PAGE.replace(card, card + second)])
    assert code == 0 and data["meta"]["skipped_count"] == 0
    assert [row["unit"] for row in data["results"]] == ["Example & Sample Unit", "Example & Other Unit"]
    code, data = invoke(pages=[PAGE.replace(card, card + second.replace("2999", "bad"))])
    assert code == 0 and data["meta"]["skipped"] == ["metro card 2 Example & Other Unit"]
    assert data["results"][0]["unit"] == "Example & Sample Unit"


def check_redirects():
    url = cli.source("metro")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/#top")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/other")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_pagination()
    check_card_boundaries()
    check_listings()
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    report["checks"].append("ses_units")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
