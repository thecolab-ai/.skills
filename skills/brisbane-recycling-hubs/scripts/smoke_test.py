#!/usr/bin/env python3
"""Check both hub directories and one live page."""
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
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.API)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    meta = {"metas": {"default": {"records_count": 4}, "custom": {
        "last-updated-custom": "2026-07-27", "update-due-custom": "2027-01-18"}}}
    recycling = dict(total_count=4, results=sample[cli.KINDS["recycling"]])
    compost = dict(total_count=4, results=sample[cli.KINDS["compost"]])
    first, *rest = recycling["results"]
    query = ("--kind", "recycling")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+10:00")
        for args in ((), ("--kind", "bad"), ("--kind", "compost", "--item", "paper"),
                     (*query, "--item", " "), (*query, "--bbox", "2,3,1,1"), (*query, "--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, recycling] * 4 + [meta, compost]
        code, result = run(*query, "--item", "blister  packs")
        assert code == 0 and result["meta"]["total_count"] == 3 and result["meta"]["directory_link_only_count"] == 1
        assert result["results"][0]["category"] == "Trial hub"
        assert result["meta"]["latest_data"] == "2026-07-27"
        code, data = run(*query, "--bbox", "153.15,-27.52,153.16,-27.51", "--format", "geojson")
        hub, = data["features"]
        assert code == 0 and hub["properties"]["listed_items"] is None
        assert hub["properties"]["item_information_url"].endswith("#dispose")
        assert run(*query, "--item", "unknown")[0] == run(*query, "--suburb", "unknown")[0] == 2
        code, result = run("--kind", "compost", "--suburb", "lota")
        assert code == 0 and result["results"][0]["name"] == "Bethania Street Community Garden"
        assert result["results"][0]["listed_items"] is None
        for bad in ([], rest, [{}, *rest], [rest[0], *rest], [dict(first, category="other"), *rest],
                    [dict(first, items_that_can_be_recycled=""), *rest]):
            fetch.side_effect = [meta, dict(recycling, results=bad)]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime(2027, 1, 19)
        fetch.side_effect = [meta, recycling]
        stale = run(*query)[1]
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
    print("[PASS] fixture hub types, item fields, bounds and errors")
    code, data = run("--kind", "recycling", "--item", "Mobile phones")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"] and all("Mobile phones" in r["listed_items"] for r in data["results"])
        print("[PASS] live mobile phone listings", len(data["results"]))
