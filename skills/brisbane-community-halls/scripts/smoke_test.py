#!/usr/bin/env python3
"""Check hall search and one live page."""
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
    first, second = sample["results"]
    meta = {"metas": {"default": {"records_count": 2}, "custom": {
        "last-updated-custom": "2026-10-22", "update-due-custom": "2026-02-25"}}}
    query = ("--search", "acacia", "--seats", "122")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+10:00")
        for args in (("--search", " "), ("--seats", "0"), ("--bbox", "2,3,1,1"), ("--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 1
        assert result["meta"]["update_due"] == "2026-02-25" and "stale" in result["meta"]["warning"]
        assert result["results"][0]["largest_room_seats"] == 122
        fetch.side_effect = [meta, sample]
        code, result = run("--search", "4074", "--disability-parking", "--format", "geojson")
        assert code == 0 and result["features"][0]["properties"]["largest_room_seats"] == 120
        assert result["features"][0]["geometry"]["coordinates"] == [152.916966067606, -27.5577585750834]
        for args in (("--search", "unknown"), (*query, "--stage"), ("--seats", "123")):
            fetch.side_effect = [meta, sample]
            assert run(*args)[0] == 2
        for bad in (dict(sample, results=[]), dict(sample, results=[first]), dict(sample, results=[first, {}]),
                    dict(sample, results=[first, dict(second, stage="unknown")]),
                    dict(sample, results=[first, dict(second, rooms_seating_capacity="100")]),
                    dict(sample, total_count=101)):
            fetch.side_effect = [meta, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2027-10-25T00:00:00+10:00")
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
    print("[PASS] fixture facilities, room seating, mixed fields, map point and incomplete response")
    code, result = run("--search", "Acacia Ridge")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and "Acacia Ridge" in result["results"][0]["location"]
    print("[PASS] live hall inventory and address")


if __name__ == "__main__":
    main()
