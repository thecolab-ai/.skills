#!/usr/bin/env python3
"""Offline Haymes directory checks."""
import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INDEX, LINKS, PAGE, SHOP, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[INDEX, LINKS]):
        assert run("search", "Bállarat")[0] == 0
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in (["hours", "../x"], ["search", ""], ["hours", SHOP, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("hours", "another")[0] == 6
        for key in ("</html>", "sunday", "VIC", "7:00 AM", "Holiday hours", "business_name", "isclickcollectstore"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run("hours", SHOP)[0] == 6, key
        fetch.return_value = PAGE.replace("Saturday: Closed (Holiday hours)", "Saturday: 8:30 - 11:30 AM")
        code, doc = run("hours", SHOP)
        assert not code and doc["results"][0]["hours"]["Saturday"] == "8:30 - 11:30 AM"
        fetch.return_value = re.sub(r'"(?:' + "|".join(cli.DAYS) + r'):[^"]*"', '""', PAGE)
        code, doc = run("hours", SHOP)
        assert not code and doc["results"][0]["hours"] == dict.fromkeys(cli.DAYS)
        assert doc["results"][0]["click_collect_flag"] and not doc["meta"]["complete"]
        fetch.return_value = re.sub(r"const matchedStore = .*?;", "const matchedStore = null;",
                                    PAGE.replace("&amp;", "&"), flags=re.S)
        assert run("hours", SHOP)[0] == 2
        fetch.return_value = PAGE.replace("matchedStore", "changedStore")
        assert run("hours", SHOP)[0] == 6
        fetch.return_value = ""
        assert run("hours", SHOP)[0] == 6
        fetch.side_effect = [INDEX, LINKS]
        assert run("search", "unknown")[0] == 2
        fetch.side_effect = [INDEX.replace("</sitemapindex>", "<sitemap><loc>" +
                             cli.LINKS.replace("_1.", "_2.") + "</loc></sitemap></sitemapindex>")]
        assert run("search", "Ballarat")[0] == 6
        first = re.search(r"<url>.*?</url>", LINKS, re.S)[0]
        for change in (re.sub(r"<lastmod>.*?</lastmod>", "", first), first.replace("2026-", "oops-")):
            fetch.side_effect = [INDEX, LINKS.replace(first, change)]
            code, doc = run("search", "Ballarat")
            assert not code and doc["meta"]["partial"] and doc["meta"]["unknown_dates"] == [1]
            assert doc["results"][0]["sitemap_modified"] is None and doc["meta"]["total"] == 2
        for change, positions in ((first * 2, [1, 2]), (first.replace("<loc>", "<loc>bad"), [1]),
                                  (first.replace("<loc>", "<loc>x</loc><loc>"), [1])):
            altered = LINKS.replace(first, change)
            fetch.side_effect = [INDEX, altered]
            code, doc = run("search", "Ballarat")
            assert not code and doc["meta"]["partial"] and doc["meta"]["total"] == 1
            assert doc["meta"]["skipped_positions"] == positions
            assert doc["meta"]["skipped_count"] == len(positions) and doc["results"][0]["slug"] == SHOP
            fetch.side_effect = [INDEX, altered]
            assert run("search", "whiteheads")[0] == 6
        for key in ("</urlset>", "/stores/", "<loc>"):
            fetch.side_effect = [INDEX, LINKS.replace(key, "")]
            assert run("search", "Ballarat")[0] == 6, key
        fetch.side_effect = cli.nzfetch.FetchError("unknown")
        fetch.side_effect.status = 404
        assert run("hours", SHOP)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("hours", SHOP)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("hours", SHOP)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("hours", SHOP)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["links", "opening times", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
