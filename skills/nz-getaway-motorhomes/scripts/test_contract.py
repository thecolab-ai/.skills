#!/usr/bin/env python3
"""Check filtered listings, units and agreement between cards and offers."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
CARD = (FIX / "card.html").read_text(encoding="utf-8")
ITEM = (FIX / "item.json").read_text(encoding="utf-8")


def second(s):
    return (s.replace("example-one", "example-two").replace("SAMPLE1", "SAMPLE2")
            .replace("Auckland", "Christchurch").replace('"position": 1', '"position": 2')
            .replace("COMING SOON | ", "").replace("4 Berth", "2 Berth").replace("4 berths", "2 berths")
            .replace("4 people", "2 people").replace('<span class="MuiBox-root mui-4jky3p">$124,990.00</span> ', ""))


def page(first=ITEM, card=CARD):
    source = [{"@type": "ItemList", "name": cli.TITLE, "itemListElement": [json.loads(first), json.loads(second(ITEM))]}]
    return (f'<html><link rel="canonical" href="{cli.URL}"/><h1>{cli.TITLE}</h1>'
            f'<script type="application/ld+json">{json.dumps(source)}</script>{card}{second(CARD)}</html>')


def run(code, *opts, body=None, error=None):
    with patch.object(cli, "fetch_text", return_value=page() if body is None else body, side_effect=error):
        data = cli.lookup([*opts, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"]
    return data


def fixtures():
    results = run(0)
    a, b = results["results"]
    assert a["stock_number"] == "SAMPLE1" and a["previous_price_nzd"] == 124990
    assert b["previous_price_nzd"] is None
    ungrouped = page(card=CARD.replace("$124,990.00", "$124990.00"))
    assert run(0, body=ungrouped)["results"] == [a, b]
    assert run(0, "--query", "sample1")["results"] == [a]
    run(2, "--query", "sample")
    assert run(0, "--query", "Exāmple–Tourer")["results"] == [a, b]
    assert a["title"].startswith("COMING SOON") and a["price_nzd"] == 114800
    assert a["kilometres"] == 54500 and a["berths"] == 4 and b["berths"] == 2
    assert run(0, "--location", "auckland", "--berths", "4", "--query", "tourer")["results"] == [a]
    assert run(0, "--berths", "2")["results"] == [b]
    for args in (("--query", " "), ("--location", "unknown"), ("--berths", "0"),
                 ("--query", "missing"), ("--location", "Auckland", "--berths", "2")):
        run(2, *args)
    for old, new in (("MuiCardContent-root", "missing"), ("MuiCardActions-root", "missing"),
                     ("$124,990.00", "$12,49,90.00"),
                     ("4 berths", "6 berths"), ("4 people", "2 people"), ("54500 km", "54500 miles"),
                     ("$114,800.00", "$14,800.00"), ("Auckland", "&#xFFFD;"), ("<p>Tourer", "<p hidden>Tourer"),
                     ("example-one", "example-three"), ("$114,800.00", "<del>$114,800.00</del>")):
        partial = run(0, body=page(card=CARD.replace(old, new)))
        assert partial["results"] == [b] and partial["meta"]["skipped"][0]["position"] == 1
        assert partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"][0]["name"] == a["title"]
        assert partial["meta"]["skipped"][0]["listing_url"].endswith("/example-one")
        run(6, "--berths", "4", body=page(card=CARD.replace(old, new)))
    for old, new in (("KMT", "SMI"), ("NZD", "AUD"), ("114800", "0"), ("114800", "124990"),
                     ("54500", "54501"), ("2024", "2022"), ("Tourer", "unknown"), ("UsedCondition", "NewCondition")):
        partial = run(0, body=page(ITEM.replace(old, new)))
        assert partial["results"] == [b] and partial["meta"]["partial"]
    assert run(0, body=page("null"))["meta"]["skipped"][0]["name"] == "Listing 1"
    for damaged in ("", page()[:-10], page(card=""), page().replace("</html>", "Load more</html>"),
                    page(ITEM.replace("SAMPLE1", "sample2")), page(ITEM.replace("example-one", "example-two"))):
        run(6, body=damaged)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"


def check_empty():
    items = json.dumps([json.loads(ITEM), json.loads(second(ITEM))])
    empty = page().replace(items, "[]").replace(CARD + second(CARD), "")
    run(6, body=empty)
    for bad in (page().replace(items, "[]"), page().replace("MuiCard-root", "other"),
                empty.replace("[]", '[], "numberOfItems": 1'),
                empty.replace("</html>", "<a rel='next'></a></html>"),
                empty.replace("</html>", "Unable to load</html>")):
        run(6, body=bad)


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/")):
        assert cli.fetch_text(url, allowed_hosts={cli.HOST}, timeout=15) == '{}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/other")):
        error = cli.lookup([])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
