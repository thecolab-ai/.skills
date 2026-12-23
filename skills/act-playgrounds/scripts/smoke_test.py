#!/usr/bin/env python3
"""Check ACT playgrounds and one live page."""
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
    meta = {"editingInfo": {"dataLastEditDate": 1789619738828}}
    count = {"count": 2}
    query = ("--name", "ockett", "--suburb", "Banks")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in (("--suburb", " "), ("--offset", "-1"), ("--bbox", "2,3,1,1")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, count, sample]
        code, result = run(*query, "--format", "geojson")
        assert code == 0 and result["meta"]["total_count"] == 1
        feature = result["features"][0]
        assert feature["geometry"]["coordinates"] == [149.0966302688843, -35.47055688089725]
        assert feature["properties"]["parking"] is None
        assert feature["properties"]["last_edited_date"] == "2021-03-25T10:05:14+00:00"
        fetch.side_effect = [meta, count, sample]
        code, result = run("--shade", "good", "--parking", "disabled parking")
        assert code == 0 and result["results"][0]["asset_id"] == "PLGR546"
        for args in (("--parking", "unknown"), ("--suburb", "unknown"), ("--offset", "2")):
            fetch.side_effect = [meta, count, sample]
            assert run(*args)[0] == 2
        fetch.side_effect = [meta, count, sample]
        code, result = run("--limit", "1", "--offset", "1")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["results"][0]["asset_id"] == "PLGR546"
        first, second = sample["features"]
        for bad in (dict(sample, exceededTransferLimit=True), dict(sample, features=[first]),
                    dict(sample, features=[first, first]), dict(sample, features=[first, dict(second, attributes={})]),
                    dict(sample, spatialReference={"wkid": 3857}), {"error": {}}):
            fetch.side_effect = [meta, count, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2028-12-23T09:00:00+00:00")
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
    print("[PASS] fixture shade, parking, map points, dates and transfer limits")
    code, result = run("--suburb", "Banks", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["suburb"] == "BANKS"
    print("[PASS] live ACT playground point and suburb")


if __name__ == "__main__":
    main()
