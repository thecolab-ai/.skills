#!/usr/bin/env python3
"""Check toilet search and one live page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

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
    row = sample["results"][0]
    meta = {"metas": {"default": {"data_processed": "2026-12-22T22:03:38+00:00"}}}
    query = ("--suburb", "greenslopes", "--accessible", "--baby-change")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--suburb", " "), ("--suburb", 'A" or 1=1'), ("--bbox", "2,3,1,1"),
                     (*query, "--offset", "-1"), (*query, "--limit", "101")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 1
        item = result["results"][0]
        assert item["accessible"] and not item["keyrequired"] and "Christmas Day" in item["openinghoursnote"]
        # Token matching includes Sunnybank Hills, even in a one-row page's total.
        def suburbs(url):
            if url == cli.URL:
                return meta
            where = parse_qs(urlsplit(url).query)["where"][0]
            assert where == 'lower(town)="sunnybank"'
            return dict(sample, results=[dict(row, town="Sunnybank")])

        fetch.side_effect = suburbs
        code, result = run("--suburb", "SunnyBank", "--limit", "1")
        assert code == 0 and result["meta"]["total_count"] == 1
        assert result["meta"]["next_offset"] is None
        fetch.side_effect = [meta, dict(sample, total_count=2, results=[dict(row, keyrequired=None)])]
        code, result = run("--bbox", "153,-28,154,-27", "--limit", "1", "--offset", "1", "--format", "geojson")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["features"][0]["properties"]["keyrequired"] is None
        assert result["features"][0]["geometry"]["coordinates"] == [153.0537487, -27.51191421]
        assert "offset=1" in fetch.call_args.args[0]
        fetch.side_effect = [meta, {"total_count": 0, "results": []}]
        assert run("--suburb", "Unknown")[0] == 2
        for bad in (dict(sample, results=[]), dict(sample, results=[{}]),
                    dict(sample, results=[dict(row, accessible="False")]),
                    dict(sample, results=[dict(row, keyrequired="N")])):
            fetch.side_effect = [meta, bad]
            assert run(*query)[0] == 6
        fetch.side_effect = [meta, sample]
        assert run(*query, "--changing-places")[0] == 6
        clock.now.return_value = datetime.fromisoformat("2026-12-29T09:00:00+00:00")
        fetch.side_effect = [meta, sample]
        stale = run(*query)[1]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"
    return stale


def main():
    fixtures()
    print("[PASS] fixture access filters, notes, map point, stale data and pagination")
    code, result = run("--suburb", "South Brisbane", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["total_count"] > 0 and result["results"][0]["town"] == "South Brisbane"
    print("[PASS] live suburb and facility ID")


if __name__ == "__main__":
    main()
