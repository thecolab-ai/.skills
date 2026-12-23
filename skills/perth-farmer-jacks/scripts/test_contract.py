#!/usr/bin/env python3
"""Offline store directory and trading hours checks."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import sample, check_fixture


def check_cases():
    store = check_fixture()
    listing = sample("directory.html")
    args = ["hours", "West Town"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=listing) as fetch:
        assert cli.request(["hours", "../"])["error"]["code"] == 2
        fetch.assert_not_called()
        result = cli.request(["stores"])
        assert result["meta"]["total"] == 1 and result["meta"]["paging_complete"]
        assert result["results"][0]["url"] == cli.BASE + "west-town/"
        for broken in ("", listing.replace("MORE", "NEXT"), listing.replace("west-town", "east-town")):
            fetch.return_value = broken
            assert cli.request(["stores"])["error"]["code"] == 6
        fetch.return_value = store.replace("Centre", "<p>Centre").replace("Call us", "</p>Call us").replace(
            "</p><p>Closed", "<br />Closed")
        assert cli.request(args)["results"][0]["trading_hours"][-1] == "Closed Christmas Day"
        assert cli.request(["hours", "East Town"])["error"]["code"] == 6
        for before, after in (("modified_time", "other"), ("TRADING HOURS", "CLOSED"), ("6000", ""),
                              ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = store.replace(before, after)
            failure = cli.request(args)
            assert failure["error"]["code"] == 6 and not failure["results"]
        fetch.return_value = store.replace(str(datetime.now(timezone.utc).year) + "-", "2001-")
        assert cli.request(args)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.request(args)["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(args)["error"]["code"] == 5
        fetch.side_effect.status = 404
        assert cli.request(args)["error"]["code"] == 2


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_cases()
    result["checks"].append("directory_hours_and_failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
