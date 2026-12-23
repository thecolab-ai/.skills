#!/usr/bin/env python3
"""Offline Harris Farm contract and failure cases."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def check_cases():
    doc = check_fixture()
    args = ["search", "fruit", "--store", "24", "--json"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc) as fetch:
        data = cli.request(args)
        assert data["results"][0]["price_aud"] == "0.82"
        assert data["results"][0]["listed_available"] is True
        assert cli.request(["search", "fruit", "--store", "east"])["error"]["code"] == 2
        for before, after in (("data-location-prices", "data-new"), ("AUD", "USD"),
                              ("0.82", "-2"), ("1 result", "2 results"), ("</html>", ""),
                              ("</li>", ""), ("fruit&quot;", "apple&quot;")):
            fetch.return_value = doc.replace(before, after)
            failure = cli.request(args)
            assert failure["error"]["code"] == 6 and failure["results"] == []
        fetch.return_value = doc.replace("1 result", "0 results").replace("<ul>", "No results found")
        assert cli.request(args)["error"]["code"] == 2
        fetch.return_value = doc.replace("1 result", "51 results").replace("ndash; Harris", "ndash; Page 2 &ndash; Harris")
        page = cli.request(args + ["--page", "2"])["meta"]
        assert page["page"] == 2 and page["partial"] and page["next_page"] is None
        assert cli.request(args)["error"]["code"] == 6
        fetch.return_value = doc.replace("24&quot;", "25&quot;").replace("data-available-locations", "other")
        row = cli.request(args)["results"][0]
        assert row["price_aud"] is None and row["listed_available"] is None
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        error = cli.request(args)["error"]
        assert error["code"] == 4 and error["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(args)["error"]["code"] == 5
        assert cli.request(args + ["--page", "0"])["error"]["code"] == 2


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_cases()
    result["checks"].append("location_price_and_failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
