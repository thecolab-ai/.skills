#!/usr/bin/env python3
"""Offline source checks and one live sensor query."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main(list(args))
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return code, result


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    query = ("--zone", "7981", "--limit", "2", "--json")
    args, _ = cli.arguments(query)
    rows, page = cli.parse(sample, args, datetime.fromisoformat("2026-12-23T10:29:00+00:00"))
    assert rows[0]["sensor_status"] == "Unoccupied" and page["next_offset"] == 2
    assert page["partial"] and not page["paging_finished"]
    rows, _ = cli.parse(sample, args, datetime.fromisoformat("2026-12-23T10:43:00+00:00"))
    assert rows[0]["stale"] and rows[0]["sensor_status"] == "unknown"
    with patch.object(cli.nzfetch, "fetch_json", return_value=sample) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T10:29:00+00:00")
        code, result = run(*query)
        assert code == 0 and result["results"][0]["kerbsideid"] == 10879
        assert result["meta"]["total_count"] == 30
        fetch.return_value = dict(sample, total_count=4)
        code, geo = run("--bbox", "144.95,-37.806,144.951,-37.805", "--limit", "2",
                        "--offset", "2", "--format", "geojson")
        assert code == 0 and geo["meta"]["paging_finished"] and geo["meta"]["partial"]
        assert "offset=2" in fetch.call_args.args[0]
        assert geo["features"][0]["geometry"]["coordinates"] == [144.9502629920902, -37.80541069713534]
        fetch.reset_mock()
        for bad in (["--zone", "abc"], ["--bay", "-3"], ["--bbox", "1,nan,3,4"],
                    ["--zone", "1", "--limit", "101"], ["--unrecognised"]):
            assert run(*bad, "--json")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = {"total_count": 0, "results": []}
        assert run("--bay", "9999999", "--json")[0] == 2
        first, second = sample["results"]
        for malformed in ([], [first], [first, first], [first, {}],
                          [dict(first, status_description="new"), second],
                          [dict(first, zone_number=2), second], [dict(first, lastupdated=None), second],
                          [dict(first, lastupdated="2099-01-01T10:00:00Z"), second]):
            fetch.return_value = dict(sample, results=malformed)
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
    print("[PASS] fixture sensor readings, stale updates, paging, GeoJSON, invalid input and failures")
    code, result = run("--bbox", "144.93,-37.86,145,-37.79", "--limit", "1", "--json")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert len(result["results"]) == 1 and result["meta"]["total_count"] > 0
    assert result["results"][0]["kerbsideid"] > 0
    print("[PASS] live Melbourne sensor page and match count")


if __name__ == "__main__":
    main()
