#!/usr/bin/env python3
"""Exercise season, rank, record, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text()
    with patch.dict(cli.LADDERS, men=("test", "example", 2)), patch.object(cli.nzfetch, "fetch_json") as fetch:
        assert run("bad")[0] == run("men", "--club", " ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = json.loads(sample)
        code, data = run("men")
        assert code == 0 and data["meta"]["clubs"] == 2
        second = data["results"][1]
        assert second["goalDifference"] == -2 and second["points"] == 1
        assert run("men", "--club", "bbb")[1]["results"] == [second]
        assert run("men", "--club", "South")[1]["results"] == [second]
        assert run("men", "--club", "unknown")[0] == 2
        assert run("women")[0] == 6
        for bad in (sample.replace("true", "false"), sample.replace("example", "old"),
                    sample.replace("BBB", "AAA"), sample.replace('"position": 2', '"position": 1'),
                    sample.replace('"played": 2', '"played": 0'), sample.replace("-2", "2"),
                    sample.replace('"lost"', '"losses"')):
            fetch.return_value = json.loads(bad)
            assert run("men")[0] == 6
        for rows in ([], json.loads(sample)["data"][:1]):
            fetch.return_value = dict(json.loads(sample), data=rows)
            assert run("men")[0] == 6
        fetch.return_value = dict(json.loads(sample), next="page2")
        assert run("men")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run("men")
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert run("men")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("men")[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture season, tables, clubs and failures")
    for league in cli.LADDERS:
        code, data = run(league)
        if code in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        if code:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        assert len(data["results"]) == cli.LADDERS[league][2]
        assert any(row["code"] == "WEL" for row in data["results"])
        print("[PASS] live", league, data["meta"]["clubs"])
