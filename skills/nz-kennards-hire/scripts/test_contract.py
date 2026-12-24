#!/usr/bin/env python3
"""Offline Kennards directory checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import LINKS, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in (["hours", "../x"], ["search", ""], ["hours", "taupo", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("hours", "another")[0] == 6
        fetch.return_value = (
            '<html><title>Find a Branch - Hire or Rent Equipment, Tools &amp; Supplies</title>'
            '<script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"layoutData":{"sitecore":{"context":{"routeParams":{}}}}}}}'
            '</script></html>'
        )
        code, doc = run("hours", "nonexistent-branch-xyz")
        assert code == 2 and doc["error"]["type"] == "invalid_input"
        assert "search" in doc["error"]["message"]
        for key in ("branchValue", "</html>", "Sunday", "NZ", "7:00AM", "25 December", "workingHours", "20261225", "postcode", "isSpecialist", "phone"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run("hours", "taupo")[0] == 6, key
        fetch.return_value = PAGE.replace("</strong>\n<script", "</strong> (26 December 2026)\n<script")
        assert run("hours", "taupo")[0] == 6
        fetch.return_value = PAGE.replace('"date": ""', '"date": "00010101T000000Z"')
        assert run("hours", "taupo")[0] == 0
        fetch.return_value = PAGE.replace('20261225', '20211225').replace('December 2026', 'December 2021')
        code, doc = run("hours", "taupo")
        assert not code and "past" in doc["meta"]["note"]
        fetch.return_value = ""
        assert run("hours", "taupo")[0] == 6
        fetch.return_value = LINKS
        assert run("search", "unknown")[0] == 2
        for slug in ("taupo", "wigram/"):
            fetch.return_value = LINKS.replace("traffic-auckland", slug)
            code, doc = run("search", "Taupō")
            assert code == 0 and doc["results"] == [{"slug": "taupo", "url": cli.STORES + "taupo"}]
            meta = doc["meta"]
            assert meta["partial"] and meta["branch_links"] == 2 and meta["skipped_count"] == 1
            assert meta["skipped_links"] == [cli.STORES + slug]
            code, doc = run("search", "unknown")
            assert code == 6 and doc["meta"]["partial"] and "rule out" in doc["error"]["message"]
        fetch.return_value = LINKS.replace("traffic-auckland", "bad/").replace("taupo", "bad/")
        assert run("search", "Taupō")[0] == 6
        for key in ("</urlset>", "/branch/", "<loc>"):
            fetch.return_value = LINKS.replace(key, "")
            assert run("search", "Taupō")[0] == 6, key
        fetch.side_effect = cli.nzfetch.FetchError("unknown")
        fetch.side_effect.status = 404
        assert run("hours", "taupo")[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("hours", "taupo")
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("hours", "taupo")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("hours", "taupo")[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["links", "opening times", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
