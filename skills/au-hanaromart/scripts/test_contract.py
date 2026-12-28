#!/usr/bin/env python3
"""Offline checks for directory integrity, ambiguous days, search and access limits."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def cases():
    page = check_fixture()
    with patch.object(cli, "fetch", return_value=page) as fetch:
        for arg in (" ", "123"):
            assert cli.request([arg])["error"]["code"] == 2
        fetch.assert_not_called()
        for arg in ("unlisted", "3166", "9999"):
            assert cli.request([arg])["error"]["code"] == 2
        knox, = cli.request(["knox"])["results"]
        assert knox["address"] is None and knox["postcode"] is None
        assert knox["warnings"][0] == "Overlapping days: Thu, Fri"
        assert cli.issues("Mon - FRI 8am-6pm Sun 9am-5pm") == ["Missing days: Sat"]
        assert "unclear" in cli.issues("Sun - Mon 9am - 10pm")[0]
        for arg in ("Queensland", "QLD", "“4870”"):
            store, = cli.request([arg])["results"]
            assert store["state"] == "QLD" and store["store"] == "CAIRNS"
        fetch.return_value = page.replace("CAIRNS", "MT DRUITT").replace("QLD", "NSW")
        for arg in ("Mōunt–Druitt", "New South Wales"):
            assert cli.request([arg])["results"][0]["store"] == "MT DRUITT"
        fetch.return_value = page.replace("Cairns central, Tenancy T160,</span><span>1/21 McLeod St, Cairns City QLD 4870", "4350 Queensland, Toowoomba")
        assert cli.request(["QLD"])["results"][0]["postcode"] == "4350"
        for old, new in (("CAIRNS", ""), ("Trading Hours", "Hours"), ("Sat", "Holiday"),
                         ("wixui-repeater__item", ""), ("Mon", "M\ufffdn"), ("MELBOURNE KNOX", "Cairns")):
            fetch.return_value = page.replace(old, new, 1)
            data = cli.request([])
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_count"] == meta["returned"] == 1
            assert meta["total"] == 2 and len(data["results"]) == 1
            assert meta["skipped"][0]["card"] == (2 if new == "Cairns" else 1)
            if old == "Sat":
                assert "CAIRNS" in meta["warning"] and meta["skipped"][0]["store"] == "CAIRNS"
                assert cli.request(["4870"])["error"]["code"] == 6
                assert cli.request(["Knox"])["results"] == data["results"]
        for old, new in (("</html>", ""), ("Trading Hours", "Hours"), ("<main>", ""),
                         ("wixui-repeater__item", ""), ("Sat", "Holiday"), ("h1", "aside"),
                         ("<main>", "<main>Service unavailable"), ("</main>", '</main><a rel="next">')):
            fetch.return_value = page.replace(old, new)
            data = cli.request([])
            assert data["error"]["code"] == 6 and not data["results"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
        assert cli.request([])["error"]["retry_after"] == "30"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request([])["error"]["code"] == 5
        fetch.side_effect = cli.nzfetch.UnexpectedReply("HTTP 404")
        assert cli.request([])["error"]["code"] == 6


def check_empty():
    page = check_fixture()
    empty = page.split("</h1>")[0] + "</h1></main></html>"
    with patch.object(cli, "fetch", return_value=empty):
        data = cli.request([])
        assert "error" not in data and not data["results"]
        assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
        assert "unknown" in data["meta"]["warning"]
        assert cli.request(["Cairns"])["error"]["code"] == 6
    orphan = page.replace('role="listitem"', '', 1).replace("wixui-repeater__item", "", 1)
    for bad in (orphan, empty.replace("<html>", "<html>Service unavailable"),
                empty.replace("<html>", "<html>Maintenance"), page.replace("listitem", "other"),
                empty.replace("</main>", "Unavailable</main>"),
                empty.replace("</html>", "<a rel='next'></a></html>")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.request([])["error"]["code"] == 6


def check_redirects():
    url = cli.URL
    page = check_fixture()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.request([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("directory_hours_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
