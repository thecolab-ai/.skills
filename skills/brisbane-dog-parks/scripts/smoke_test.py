#!/usr/bin/env python3
"""Check dog park search and one live page."""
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
    row = sample["results"][0]
    meta = {"metas": {"custom": {"last-updated-custom": "2026-10-06", "update-due-custom": "2027-11-18"}}}
    query = ("--suburb", "new farm", "--small-dogs", "--lighting", "--fencing", "full")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in (("--fencing", "maybe"), ("--suburb", " "), ("--suburb", 'A" or 1=1'), ("--bbox", "2,3,1,1"),
                     (*query, "--offset", "-1"), (*query, "--limit", "101")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 1
        item = result["results"][0]
        assert item["park_name"] == "POWERHOUSE PARK" and item["dog_agility_equipment"] == "NO"
        fetch.side_effect = [meta, dict(sample, total_count=2)]
        code, result = run("--bbox", "153,-28,154,-27", "--limit", "1", "--offset", "1", "--format", "geojson")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["features"][0]["properties"]["park_number"] == "D1535"
        assert result["features"][0]["geometry"] == row["geo_shape"]["geometry"]
        assert "offset=1" in fetch.call_args.args[0]
        # ODS LIKE finds whole words only. Substrings must be filtered before local paging.
        other = dict(row, objectid="33", park_name="ANOTHER PARK")
        fetch.side_effect = [meta, dict(total_count=2, results=[other, row])]
        code, result = run("--park", "house", "--limit", "1")
        assert code == 0 and result["meta"]["total_count"] == 1
        assert result["results"][0]["park_name"] == "POWERHOUSE PARK"
        assert "like" not in fetch.call_args.args[0]
        fetch.side_effect = [meta, dict(total_count=2, results=[other, row])]
        code, result = run("--park", "park", "--limit", "1", "--offset", "1")
        assert code == 0 and result["results"][0]["objectid"] == "32"
        fetch.side_effect = [meta, dict(total_count=2, results=[row])]
        assert run("--park", "POWER")[0] == 6
        fetch.side_effect = [meta, {"total_count": 0, "results": []}]
        assert run("--suburb", "Unknown")[0] == 2
        for bad in (dict(sample, results=[]), dict(sample, results=[{}]),
                    dict(sample, results=[dict(row, fencing="NEW")]),
                    dict(sample, results=[dict(row, suburb="KELVIN GROVE")]),
                    dict(sample, results=[dict(row, lighting=None)])):
            fetch.side_effect = [meta, bad]
            assert run(*query)[0] == 6
        fetch.side_effect = [meta, sample]
        assert run(*query, "--agility")[0] == 6
        damaged = dict(type="Polygon", coordinates=[[[153, -27.4]]])
        fetch.side_effect = [meta, dict(sample, results=[dict(row, geo_shape=dict(geometry=damaged))])]
        assert run(*query, "--format", "geojson")[0] == 6
        clock.now.return_value = datetime.fromisoformat("2027-11-19T00:00:00+10:00")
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
    print("[PASS] fixture amenities, polygon, stale data and pagination")
    code, result = run("--suburb", "NEW FARM", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["total_count"] > 0 and result["results"][0]["suburb"] == "NEW FARM"
    print("[PASS] live suburb and park search")


if __name__ == "__main__":
    main()
