#!/usr/bin/env python3
"""Check parking inventories and a single zone."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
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
    streets = sample[cli.STREETS]
    signs = sample[cli.SIGNS]
    query = ("--zone", "7981")

    def catalogue(date="2026-06-25T00:55:43+00:00"):
        info = [dict(dataset_id=key, metas={"default": dict(data_processed=date, records_count=len(sample[key]))})
                for key in sample]
        return dict(total_count=2, results=info)

    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        for args in ((), ("--street", " "), ("--zone", "0"), (*query, "--street", "Victoria Street")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [catalogue(), streets, signs] * 5
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 1
        zone, = result["results"]
        assert zone["street_segments"][0]["segment_id"] == 20983
        assert {s["days"] for s in zone["sign_plates"]} == {"Sat", "Mon-Fri"}
        assert run("--zone", "7500")[1]["results"][0]["street_segments"] is None
        assert run("--street", "grey street")[1]["results"][0]["sign_plates"] is None
        assert len(run("--street", "College Crescent")[1]["results"][0]["street_segments"]) == 4
        assert run("--street", "Missing Street")[0] == 2
        empty = catalogue()
        for item in empty["results"]:
            if item["dataset_id"] == cli.SIGNS:
                item["metas"]["default"]["records_count"] = 0
        fetch.side_effect = [empty, streets, signs[:0]]
        code, result = run(*query)
        assert code == 0 and result["results"][0]["street_segments"]
        assert result["results"][0]["sign_plates"] is None and "No sign plates listed" in result["meta"]["warning"]
        for item in empty["results"]:
            item["metas"]["default"]["records_count"] = len(signs) if item["dataset_id"] == cli.SIGNS else 0
        fetch.side_effect = [empty, [], signs]
        code, result = run("--street", "Victoria Street")
        assert code == 0 and result["results"] == [] and "No street segments listed" in result["meta"]["warning"]
        for bad in ([dict(catalogue(), error="unavailable")], [{}], [catalogue(), []],
                    [catalogue(), streets, signs[1:]], [catalogue(), streets, [{}, *signs[1:]]],
                    [catalogue(), streets, [dict(signs[0], time_restrictions_start="25:15:00"), *signs[1:]]]):
            fetch.side_effect = bad
            assert run(*query)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture zones, incomplete joins and failures")
    code, data = run("--zone", "7340")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"][0]["zone"] == 7340
        print("[PASS] live zone lookup", data["meta"]["sign_rows"], "sign rows")
