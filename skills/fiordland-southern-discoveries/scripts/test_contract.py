#!/usr/bin/env python3
"""Check comparison filters, partial records and unavailable sources."""
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, code=0):
    with patch.object(cli, "fetch_text", side_effect=[page]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL.rstrip("/"))
        assert cli.lookup([])["meta"]["total"] == 4
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL.split("/compare")[0])
        assert cli.lookup([])["error"]["code"] == 6
    empty = PAGE.split("compareItems = ")[0] + "compareItems = [];</script>"
    query(page=empty, code=6)
    query(page=empty + "<a rel='next'>", code=6)
    fixtures()
    trip, = query("--search", "coach cruise and fly", "--departure", "Tē–Anau")["results"]
    assert trip["departure_warning"] and trip["journey_departs"] == ["Queenstown"]
    assert query("--destination", "Milford Sound", "--departure", "Wānaka")["meta"]["returned"] == 1
    query("--departure", " ’ ", code=2)
    query("--departure", "Anau", code=2)
    query("--search", ",", code=2)
    assert trip["food_options"] is None
    assert query("--search", "flight and cruise")["meta"]["returned"] == 1
    assert query("--search", "flight & cruise")["meta"]["returned"] == 1
    jet = PAGE.replace('"Nature Cruise"', '"Fiordland Jet"')
    assert query("--search", "and Jet", page=jet)["results"][0]["title"] == "Fiordland Jet"
    food = ['Picnic included at 12.30pm only', 'Tea &amp; coffee (pre-order)']
    menu = json.dumps([{"description": label} for label in food])
    with_menu = PAGE.replace('"title": "Nature Cruise"', '"title": "Nature Cruise", "experienceFoodMenu": ' + menu)
    expected = [food[0], "Tea & coffee (pre-order)"]
    assert query(page=with_menu)["results"][0]["food_options"] == expected
    assert query(page=with_menu.replace(menu, '[{}]'))["results"][0]["food_options"] is None
    blank = with_menu.replace(food[1], "&nbsp;")
    assert query(page=blank)["results"][0]["food_options"] is None
    with patch.object(cli, "fetch_text", return_value=with_menu), patch("sys.stdout", new_callable=io.StringIO) as out:
        assert cli.main(["--search", "Nature Cruise"]) == 0
        assert all(label in out.getvalue() for label in expected)
    data = query("--search", "nature", "--destination", "MILFORD sound")
    assert data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    assert data["results"][0]["outbound_transport"] == ["Self Drive"]
    assert query("--destination", "milford-sound")["meta"]["returned"] == 3
    assert query("--destination", "Wanaka")["results"][0]["from_nzd"] == "859.00"
    for args in [("--destination", "Wan"), ("--destination", "-"), ("--search", " "),
                 ("--search", "missing"), ("--page", "2")]:
        query(*args, code=2)
    for page in ("", PAGE[:-15], PAGE + PAGE, PAGE.replace("from $", "save $"),
                 PAGE + '<a rel="next">', PAGE + '<link rel = "next" href="/compare/2/">',
                 PAGE + '<a href="?page=2">', PAGE.replace('"price"', '"fee"'),
                 PAGE.split("compareItems = ")[0] + "compareItems = null;</script>"):
        query(page=page, code=6)
    for page in (PAGE.replace('"179.00"', '"0.00"'), PAGE.replace('"179.00"', 'null'),
                 PAGE.replace('"179.00"', '"POA"'), PAGE.replace('"transport"', '"road"', 1),
                 PAGE.replace('https://www.southerndiscoveries.co.nz/', 'https://example.org/', 1)):
        meta = query(page=page)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 3
        assert "Nature Cruise" in meta["skipped"][0]
        query("--search", "Nature Cruise", page=page, code=6)
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
