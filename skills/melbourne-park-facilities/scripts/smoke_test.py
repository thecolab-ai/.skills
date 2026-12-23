#!/usr/bin/env python3
"""Check outdoor facilities and one live page."""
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
    tap, bbq = sample
    info = {"records_count": 1, "data_processed": "2026-12-04T16:01:53+00:00"}
    meta = {"metas": {"default": info}}
    query = ("--kind", "fountain", "--search", "ourke")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--kind", "grill"), ("--kind", "bbq", "--search", " "),
                     (*query, "--offset", "-1"), (*query, "--bbox", "2,3,1,1")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, [tap]]
        code, result = run(*query, "--format", "geojson")
        assert code == 0 and result["features"][0]["geometry"]["coordinates"] == [144.9647509211, -37.8138655973]
        fetch.side_effect = [meta, [bbq]]
        assert run("--kind", "bbq", "--search", "royal park")[1]["results"][0]["assetid"] == "1110857"
        for args in (("--kind", "bbq", "--search", "unknown"), ("--kind", "bbq", "--offset", "1")):
            fetch.side_effect = [meta, [bbq]]
            assert run(*args)[0] == 2
        info["records_count"] = 2
        fetch.side_effect = [meta, [dict(tap, assetid="1234567", evaluationdate=None), tap]]
        code, result = run(*query, "--limit", "1", "--offset", "1")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["results"][0]["evaluationdate"] is None
        for bad in ([], [tap], [tap, tap], [tap, {}], [tap, bbq], [tap, dict(tap, geo_point_2d=None)]):
            fetch.side_effect = [meta, bad]
            assert run(*query)[0] == 6
        info["data_processed"] = "2024-01-01T00:00:00Z"
        fetch.side_effect = [meta]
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
    print("[PASS] fixture equipment, local filters, date, missing records and map points")
    code, result = run("--kind", "fountain", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["type"] == "Drinking Fountain"
    assert result["meta"]["inventory_count"] == result["meta"]["total_count"]
    print("[PASS] live drinking fountain inventory")


if __name__ == "__main__":
    main()
