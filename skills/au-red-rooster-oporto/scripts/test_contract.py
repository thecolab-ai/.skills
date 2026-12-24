#!/usr/bin/env python3
"""Offline tests for schedule exceptions, locator identity and fetch failures."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture, page


def cases():
    doc = check_fixture()
    index, obj = doc["index"], doc["restaurant"]
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        for args in (["example", "find", "x"], ["oporto", "find", " "], ["red-rooster", "hours", "../x"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = index
        assert cli.request(["oporto", "find", "missing"])["error"]["code"] == 2
        assert cli.request(["oporto", "hours", "example"])["error"]["code"] == 2
        fetch.side_effect = [index, page(dict(obj, openingHoursSpecification=[]))]
        row, = cli.request(ARGS)["results"]
        assert row["hours"] == {} and row["unknown_days"] == cli.DAYS
        for bad in (index.replace("</html>", ""), index.replace("</html>", '<a rel="next"></a></html>'),
                    index.replace("Example</span>", "Different</span>", 1)):
            fetch.side_effect = [bad]
            assert cli.request(ARGS)["error"]["code"] == 6
        for old, new in (("20:30", "28:30"), ("Monday", "Moonday"), ("Tuesday", "Monday"),
                         ("Example/", "Other/"), ("openingHoursSpecification", "hours"),
                         ("</html>", ""), ("addressRegion", "state")):
            fetch.side_effect = [index, page(obj).replace(old, new)]
            result = cli.request(ARGS)
            assert result["error"]["code"] == 6 and not result["results"], old
        fetch.side_effect = [index, cli.nzfetch.RateLimited("HTTP 429", retry_after="60")]
        assert cli.request(ARGS)["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("branch_identity_weekdays_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
