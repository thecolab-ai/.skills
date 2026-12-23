#!/usr/bin/env python3
"""Offline snapshots and a bounded live branch check."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.API)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    resource = dict(name="Queensland Public Libraries 2026", format="CSV", datastore_active=True,
                    last_modified="2026-07-20T21:43:57.046157", id="0cfcb57e-4cfc-41ca-a337-39ce1cb99344")
    package = dict(success=True, result=dict(resources=[resource]))
    query = ("--search", "agnes water")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        for args in ((), ("--search", " "), ("--search", "40"), ("--bbox", "1,nan,3,4")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [package, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["directory_count"] == 2
        hours = result["results"][0]["hours"]
        assert hours["Sunday"] == "Closed" and hours["Monday"] == "9:00am-1:00pm; 2:00-5:00pm"
        assert result["meta"]["latest_data"] == resource["last_modified"]
        fetch.side_effect = [package, sample]
        code, geo = run("--search", "4000", "--bbox", "153,-28,154,-27", "--format", "geojson")
        assert code == 0 and geo["features"][0]["geometry"]["coordinates"] == [153.0224554, -27.4708367]
        fetch.side_effect = [package, sample]
        assert run("--search", "unknown")[0] == 2
        first, second = sample["result"]["records"]
        for records in ([first], [first, first], [{}, second], [dict(first, Monday=1), second]):
            fetch.side_effect = [package, dict(success=True, result=dict(total=2, records=records))]
            assert run(*query)[0] == 6
        first["Monday"] = None
        fetch.side_effect = [package, sample]
        assert run(*query)[1]["results"][0]["hours"]["Monday"] is None
        first["Branch Type"] = "Mobile"
        fetch.side_effect = [package, sample]
        assert run(*query)[0] == 2
        clock.now.return_value = datetime(2029, 1, 1)
        fetch.side_effect = [package]
        assert run(*query)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture branch search, schedules, map points, stale or short data and errors")
    code, result = run("--search", "Brisbane Square")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["directory_count"] > 0 and result["results"][0]["postcode"] == "4000"
    print("[PASS] live directory edition and branch postcode")


if __name__ == "__main__":
    main()
