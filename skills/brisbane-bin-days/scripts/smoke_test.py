#!/usr/bin/env python3
"""Check calendar handling and one live street."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

STREET = ("--suburb", "New Farm", "--street", "Brunswick St")


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    row = sample["results"][0]
    meta = {"metas": {"default": {"data_processed": "2026-12-22T14:38:22+00:00"}}}
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 9, tzinfo=cli.BRISBANE)
        for args in ((), ("--suburb", " "), (*STREET, "--unit", "2"),
                     ("--suburb", 'A" or 1=1'), (*STREET, "--number", "1/2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, sample]
        code, result = run(*STREET)
        assert code == 0 and result["meta"]["properties"] == 626
        assert result["results"][0]["next_yellow_bin"] == "2026-12-30"
        assert result["results"][0]["large_items_week_start"] == "2027-01-11"
        address = dict(row, house_number="12", house_number_suffix="A", unit_number="3",
                       items_out_on_footpath="2026-08-15", date_of_collection="2026-08-17")
        fetch.side_effect = [meta, dict(sample, results=[address])]
        code, result = run(*STREET, "--number", "12a", "--unit", "3")
        assert code == 0 and result["results"][0]["week_start_before_today"]
        assert "house_number_suffix%3D%22A%22" in fetch.call_args.args[0]
        assert "unit_number" not in str(result)
        fetch.side_effect = [meta, {"total_count": 0, "results": []}]
        assert run("--suburb", "Unknown")[0] == 2
        fetch.side_effect = [meta, dict(sample, total_count=2)]
        assert run(*STREET)[0] == 6
        for changes in (dict(next_green_bin=None), dict(next_red_bin="2026-12-16"),
                        dict(suburb="OTHER"), dict(collection_day="THURSDAY"), dict(properties=0)):
            fetch.side_effect = [meta, dict(sample, results=[dict(row, **changes)])]
            assert run(*STREET)[0] == 6
        fetch.side_effect = [meta, dict(sample, results=[{}])]
        assert run(*STREET)[0] == 6
        clock.now.return_value = datetime(2026, 12, 27, 9, tzinfo=cli.BRISBANE)
        fetch.side_effect = [meta]
        assert run(*STREET)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*STREET)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*STREET)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture calendar groups, dates, address filters, errors")
    code, result = run(*STREET)
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["properties"] > 0 and result["results"][0]["next_red_bin"]
    print("[PASS] live Brisbane calendar and grouped street schedule")


if __name__ == "__main__":
    main()
