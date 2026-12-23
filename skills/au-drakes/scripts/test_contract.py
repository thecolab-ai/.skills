#!/usr/bin/env python3
"""Offline spatial, parser and access cases."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def cases():
    row = check_fixture()
    with patch.object(cli.nzfetch, "fetch_json", return_value=[row]) as fetch:
        geo = cli.lookup(ARGS + ["--format", "geojson", "--bbox", "138,-35,139,-34"])
        assert geo["features"][0]["geometry"]["coordinates"] == [138.59, -34.94]
        assert cli.lookup(ARGS + ["--bbox", "152,-28,154,-27"])["error"]["code"] == 2
        assert cli.lookup(["near", "nan", "138"])["error"]["code"] == 2
        fetch.return_value = [dict(row, id=i) for i in range(25)]
        info = cli.lookup(ARGS)["meta"]
        assert info["partial"] and info["total"] is None and not info["paging_complete"]
        fetch.return_value = []
        assert cli.lookup(ARGS)["error"]["code"] == 2
        for changes in ({"state": "XX"}, {"lat": "NaN"}, {"distance": "12"},
                        {"store_opening_hours": "<p>Monday Closed</p>"}, {"store": None}):
            fetch.return_value = [dict(row, **changes)]
            assert cli.lookup(ARGS)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        error = cli.lookup(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.lookup(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(ARGS)["error"]["code"] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("location_and_failure_cases")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
