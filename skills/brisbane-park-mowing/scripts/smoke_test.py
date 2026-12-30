#!/usr/bin/env python3
"""Verify mowing records and incomplete service."""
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
    a, b = sample["results"]
    query = ("--number", "d1917", "--limit", "2")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T21:00:00+10:00")
        for args in ((), ("--park", 'a"'), ("--number", " "), (*query, "--offset", "-1")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = sample
        code, result = run(*query)
        first, second = result["results"]
        assert code == 0 and result["meta"]["next_offset"] == 2
        assert first["percent_serviced"] == 0 and first["service"] == "Not able to service"
        assert first["next_cut"] == "2026-12-23" and first["scheduled_start"] == "2026-12-28"
        assert second["percent_serviced"] == 100
        assert run(*query, "--offset", "3")[1]["meta"]["paging_finished"]
        assert "offset=3" in fetch.call_args.args[0]
        for rows in ([a], [b, a], [{}, {}], [dict(a, percentserviced=101)] * 2,
                     [dict(a, park_number="X"), b], [dict(a, uploaded_to_open_data_at="2027-12-01T10:00:00Z")] * 2):
            fetch.return_value = dict(sample, results=rows)
            assert run(*query)[0] == 6
        fetch.return_value = dict(sample, results=[dict(a, uploaded_to_open_data_at="2026-12-01T10:00:00Z"), b])
        stale = run(*query)[1]
        fetch.return_value = dict(total_count=0, results=[])
        assert run("--park", "unknown", "--offset", "1")[0] == 2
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
    print("[PASS] fixture service outcome, dates, paging and failures")
    code, data = run("--suburb", "Wynnum", "--limit", "3")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"][0]["suburb"] == "WYNNUM"
        print("[PASS] live mowing records", data["meta"]["latest_data"])
