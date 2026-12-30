#!/usr/bin/env python3
"""Verify recent monitoring rounds and missing measurements."""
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
    first, *rest = sample["results"]
    query = ("--site", "sandgate")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+10:00")
        for args in (("--site", " "), ("--rounds", "7"), ("--rounds", "0")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = sample
        code, result = run(*query)
        assert code == 0 and result["meta"]["latest_data"] == "2026-12-16"
        a, b = result["results"]
        assert not a["tested"] and a["source_value"] == "NT" and a["enterococci_cfu_per_100_ml"] is None
        assert b["tested"] and b["date"] == "2026-12-07" and b["enterococci_cfu_per_100_ml"] == 21
        assert run("--site", "unknown")[0] == 2
        assert run()[1]["meta"]["total_count"] == 22
        fetch.return_value = dict(sample, results=[dict(first, value="0"), *rest])
        assert run(*query)[1]["results"][0]["enterococci_cfu_per_100_ml"] == 0
        for bad in ([], rest, [rest[0], *rest],
                    [dict(first, date="2026-12-17"), *rest], [first, *rest[:-1], rest[-2]]):
            fetch.return_value = dict(sample, results=bad)
            assert run(*query)[0] == 6
        fetch.return_value = dict(sample, results=[dict(first, value="trace"), *rest])
        code, result = run(*query)
        assert not code and result["results"] == [b] and result["meta"]["skipped_count"] == 1
        fetch.return_value = sample
        clock.now.return_value = datetime(2027, 3, 1)
        stale = run(*query)[1]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"
    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture NT, dates, incomplete rounds and failures")
    code, data = run("--rounds", "1")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and len(data["results"]) + data["meta"]["skipped_count"] == cli.SITES
        print("[PASS] live reporting round", data["meta"]["latest_data"])
