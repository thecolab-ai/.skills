#!/usr/bin/env python3
"""Foodland directory parser and failure cases."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def cases():
    doc = check_fixture()
    args = ["find", "5000", "--json"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc) as fetch:
        assert cli.lookup(args)["results"][0]["postcode"] == "5000"
        assert cli.lookup(["find", "missing"])["error"]["code"] == 2
        fetch.return_value = doc.replace("Example SA  5000", "Broken Hill NSW 2880").replace(
            "</ul>", '<li><span class="column-left">Public Holiday</span>'
            '<span class="column-right">9:00am - 1:00pm</span></li></ul>')
        row = cli.lookup(["find", "2880"])["results"][0]
        assert row["time_zone"] == "Australia/Broken_Hill"
        assert row["hours"]["Public Holiday"] == "9:00am - 1:00pm"
        for before, after in (("column-left", "new"), ("Monday", "Tuesday"),
                              ("7:00am", "29:00am"), ("</html>", ""), ("SA", "WA"),
                              ('value="456"', 'value="123"'), ("</article>", "")):
            fetch.return_value = doc.replace(before, after)
            error = cli.lookup(args)
            assert error["error"]["code"] == 6 and not error["results"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        error = cli.lookup(args)["error"]
        assert error["code"] == 4 and error["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.lookup(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(args)["error"]["code"] == 5
        assert cli.lookup(["find", "50"])["error"]["code"] == 2


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("hours_and_failure_cases")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
