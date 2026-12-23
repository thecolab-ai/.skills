#!/usr/bin/env python3
"""Verify repository and failure contracts offline."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, XML, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch", return_value=XML) as fetch:
        for args in (["search", "--state", "XY"], ["hours", "../cart"], ["search", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("search", "unknown suburb")[0] == 2 and run("hours", "s123")[0] == 2
        for bad in ("", XML[:-12], XML.replace("urlset", "sitemapindex"), XML.replace("s057", "s002")):
            fetch.return_value = bad
            assert run("search")[0] == 6
        for key in ("</html>", "Tue", "Closed", "Standard Opening Hours", "s002", "Special Opening Hours"):
            fetch.side_effect = [XML, PAGE.replace(key, "changed")]
            assert run("hours", "s002")[0] == 6, key
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("search")
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = [XML, cli.nzfetch.Blocked("HTTP 403")]
        assert run("hours", "s002")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("search")[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["sitemap", "schedules", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
