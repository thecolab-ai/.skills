#!/usr/bin/env python3
"""Check date ranges and street matches before one live export."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    rows = sample.pop("rows")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T12:00:00+00:00")
        assert run("--covering-date", "2026-02-29")[0] == 2
        assert run("--road", "  ")[0] == 2
        fetch.assert_not_called()
        for day in ("2026-12-05", "2027-02-05"):
            fetch.side_effect = [sample, rows]
            code, data = run("--suburb", "albion", "--road", "Amy", "--covering-date", day)
            assert code == 0 and data["meta"]["total_count"] == 1
            r, = data["results"]
            assert r["matched_fields"] == ["1st_cross_street"] and r["finish_time"] == "04:00:00"
            assert r["period"] == "Overnight" and r["certificate"] == "224349-1"
            assert "contact" not in r and "contact" not in data["meta"]["source_url"]
        fetch.side_effect = [sample, rows]
        assert run("--road", "riding")[1]["results"][0]["period"] == "Weekends"
        for query in (("--suburb", "Alb"), ("--road", "unknown"), ("--covering-date", "2027-02-06")):
            fetch.side_effect = [sample, rows]
            assert run(*query)[0] == 2
        for bad in ([], rows[:1], rows*2, [rows[0]]*2, [rows[0], {}],
                    [rows[0], dict(rows[1], start_time="25:00:00")],
                    [rows[0], dict(rows[1], end_date="2025-01-01")]):
            fetch.side_effect = [sample, bad]
            assert run("--suburb", "Albion")[0] == 6
        clock.now.return_value = datetime.fromisoformat("2026-12-30T00:00:00+00:00")
        fetch.side_effect = [sample, rows]
        stale = run()[1]
        for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                          (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = exc
            assert run()[0] == code
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
        assert run()[1]["error"]["retry_after"] == "30"
    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar bounds, street filters, truncation and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0, data.get("error")
        assert len(data["results"]) == data["meta"]["dataset_count"] > 0
        assert all(r["certificate"] and "contact" not in r for r in data["results"])
        print("[PASS] live complete council export", len(data["results"]))
