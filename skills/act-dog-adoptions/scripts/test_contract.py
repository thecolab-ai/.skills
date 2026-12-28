#!/usr/bin/env python3
"""Verify dog cards, counts and errors offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli
from smoke_test import PAGE, NOW, fixture
from contract_test import audit_skill


def run(expected, args=(), page=PAGE, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with (patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]),
          patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(StringIO()) as out):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == expected
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert doc["error"]["code"] == expected and not doc["results"]
    return doc


def checks():
    fixture()
    assert run(0, ("--size", "‘Extra–Lārge’", "--sex", " Māle "))["results"][0]["name"] == "ExampleC"
    cross, = run(0, ("Hōund cross", "--sex", "‘Fēmale’"))["results"]
    assert cross["breed"] == "Hound X"
    assert run(0, ("cross",), PAGE.replace("Spaniel", "Boxer"))["meta"]["returned"] == 1
    assert run(0, ("Hound X",), PAGE.replace("Hound X", "Hound Cross"))["results"][0]["name"] == "ExampleA"
    photo = cli.URL.split("/pets-")[0] + "/__data/assets/image/0003/123/Test-Dog.jpg"
    illustrated = PAGE.replace("<h2>", f'<div style="background-image:url({photo})"></div><h2>', 1)
    doc = run(0, page=illustrated)
    first, second, _ = doc["results"]
    assert first["photo_url"] == photo and second["photo_url"] is None
    with patch.object(cli, "lookup", return_value=doc), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0
    assert photo in out.getvalue()
    assert run(0, page=illustrated.replace(photo, "javascript:alert"))["results"][0]["photo_url"] is None
    assert run(0, ("hound", "--sex", "Female"))["results"][0]["name"] == "ExampleA"
    assert run(0, ("--size", "large"))["meta"]["returned"] == 1
    assert run(0, ("--size", "Extra Large"))["results"][0]["name"] == "ExampleC"
    assert run(0, ("exampleb",))["results"][0]["age"] == "9 months old"
    for args in [(" ",), ("unknown",), ("--sex", "both"), ("hound", "--size", "small"), ("--size", "xs")]:
        run(2, args)
    for bad in ["", PAGE[:-8], PAGE.replace("2026", "2099"),
                PAGE.replace(">3</span>", ">4</span>"),
                PAGE.replace("</html>", '<a REL = next href="?page=2">More</a></html>'),
                PAGE.replace("</html>", '<a rel="nofollow next" href="/more">More</a></html>'),
                PAGE.replace("</html>", '<a href="?page=2">2</a></html>'),
                PAGE + '<a rel="next">Next</a>']:
        run(6, page=bad)
    assert "over a day" in run(0, page=PAGE.replace("24 December", "21 December"))["meta"]["warning"]
    empty = PAGE.replace(">3</span>", ">0</span>").split('<div class="column-div')[0] + '<h2>How to adopt</h2></html>'
    assert "No dogs listed" in run(0, page=empty)["meta"]["warning"]
    run(6, page=empty.replace("<h2>", "unavailable<h2>"))
    run(6, page=empty.replace(">0</span>", ">1</span>"))
    run(6, page=PAGE.replace(">3</span>", ">0</span>"))
    run(6, page=PAGE.replace("column-div", "other"))
    run(6, final=cli.URL + "/maintenance")
    run(0, final=cli.URL + "/")
    for bad in [PAGE.replace("Size:", "Height:", 1), PAGE.replace("Hound X", ""),
                PAGE.replace("examplea", "../examplea"), PAGE.replace("</a>", "", 1)]:
        meta = run(0, page=bad)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2
        assert meta["skipped"][0]["name"] == "ExampleA"
        run(6, ("examplea",), bad)
    assert run(0, page=PAGE.replace("exampleb", "examplea"))["meta"]["skipped_count"] == 1
    with patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError):
        assert "Australia/Sydney" in run(3)["error"]["message"]
    run(4, page=cli.nzfetch.Blocked("403"))
    run(5, page=cli.nzfetch.FetchError("timeout"))
    assert run(4, page=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["listing total", "dog details", "partial", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
