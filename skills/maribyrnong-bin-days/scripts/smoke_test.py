#!/usr/bin/env python3
"""Check Maribyrnong zones and one live page."""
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
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    meta = {"editingInfo": {"dataLastEditDate": 1794533644234}}
    count = {"count": 2}
    query = ("--point", "144.9,-37.8")
    a, b = sample["features"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--zone", "0"), ("--zone", "12"), ("--point", "-37.8,144.9"),
                     ("--point", "144.9,nan"), ("--point", "not a point"), (*query, "--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, count, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 2 and result["meta"]["ambiguous"]
        assert [x["zone"] for x in result["results"]] == ["4", "9"]
        assert result["results"][0]["recycling"] == "Tuesday - Green Zone"
        assert result["results"][1]["green_waste"] == "Friday - Week 2"
        assert all("geometry=144.9%2C-37.8" in x.args[0] and "inSR=4326" in x.args[0]
                   for x in fetch.call_args_list[-2:])
        fetch.side_effect = [meta, {"count": 1}, {"features": [b]}]
        code, result = run("--zone", "4")
        assert code == 0 and not result["meta"]["ambiguous"]
        fetch.side_effect = [meta, {"count": 1}, {"features": [b]}]
        assert run("--zone", "9")[0] == 6
        fetch.side_effect = [meta, {"count": 0}, sample]
        assert run(*query)[0] == 6
        for bad in (dict(sample, exceededTransferLimit=True), {"features": [a]}, {"features": [a, a]},
                    {"features": [{}, {}]}, {"error": {}}):
            fetch.side_effect = [meta, count, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2028-12-23T09:00:00+00:00")
        fetch.side_effect = [meta, count, sample]
        assert run(*query)[0] == 0
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture intersecting zones, schedules, dates and transfer limits")
    code, result = run("--point", "144.88,-37.79")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["garbage"]
    print("[PASS] live Maribyrnong point query")


if __name__ == "__main__":
    main()
