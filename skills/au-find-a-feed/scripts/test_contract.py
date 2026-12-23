#!/usr/bin/env python3
"""Offline Find a Feed contract and failure cases."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import FIXTURES, check_fixture


def check_cases():
    page = check_fixture()
    category = (FIXTURES / "category.html").read_text()
    args = ["list", "food-pantries"]
    lookup = ["details", "food-pantries/west-town"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=category) as fetch:
        assert cli.request(["details", "food-pantries/../"])["error"]["code"] == 2
        assert cli.request(["list", "unknown"])["error"]["code"] == 2
        fetch.assert_not_called()
        result = cli.request(args + ["--match", "OTHER"])
        assert result["meta"]["page_total"] == 2 and result["meta"]["returned"] == 1
        assert result["results"][0]["id"] == "bill-crews-foundation/other-town"
        assert cli.request(args + ["--match", "absent"])["error"]["code"] == 2
        for broken in ("", category.replace("</article>", "", 1), category.replace("<p>", "<b>"),
                       category.replace("</html>", ""), category.replace("<html>", '<html><a rel="next">')):
            fetch.return_value = broken
            failure = cli.request(args)
            assert failure["error"]["code"] == 6 and not failure["results"]
        dated = page.replace("membership", "membership&#xA;Date: 2026-04-04")
        assert cli.detail(dated, date(2026, 4, 4))["service_date"] == "2026-04-04"
        for broken in (page.replace("Who can come?", "Details"), page.replace("west-town", "east-town"),
                       dated.replace("2026-04-04", "2000-01-01"), dated.replace("04-04", "15-05")):
            fetch.return_value = broken
            assert cli.request(lookup)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.request(args)["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(args)["error"]["code"] == 5
        fetch.side_effect.status = 404
        assert cli.request(lookup)["error"]["code"] == 2


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_cases()
    result["checks"].append("listings_cost_dates_and_failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
