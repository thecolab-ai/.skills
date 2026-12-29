#!/usr/bin/env python3
"""Check Gold Coast dog areas and one live page."""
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
    meta = {"editingInfo": {"dataLastEditDate": 1797699996894}}
    count = {"count": 5}
    query = ("--name", "arry bond", "--suburb", "Southport")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "arcgis_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--suburb", " "), ("--name", ""), (*query, "--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, count, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 2 and result["meta"]["paging_finished"]
        first, second = result["results"]
        assert first["dog_area_type"] == "DOG EXERCISE AREAS" and "Jun-Aug" in first["time_restrictions"]
        assert second["dog_area_type"] == "PLAYGROUND IN DOLA" and second["time_restrictions"] is None
        assert second["swimming_access"] == "YES" and "no dogs in playgrounds" in result["meta"]["warning"]
        fetch.side_effect = [meta, count, sample]
        code, result = run("--name", "Broadwater")
        assert code == 0 and result["results"][0]["dog_area_type"] == "NO DOGS ALLOWED"
        for args in (("--name", "unknown"), ("--suburb", "South"), ("--name", "Dux", "--suburb", "Southport")):
            fetch.side_effect = [meta, count, sample]
            assert run(*args)[0] == 2
        rows = sample["features"]
        for bad in (dict(sample, exceededTransferLimit=True), dict(sample, features=rows[:-1]),
                    dict(sample, features=[{}] * 5),
                    {"error": {}}):
            fetch.side_effect = [meta, count, bad]
            assert run(*query)[0] == 6
        fetch.side_effect = [meta, count, dict(sample, features=[*rows[:-1], {}])]
        code, partial = run(*query)
        assert code == 0 and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == [second]
        clock.now.return_value = datetime.fromisoformat("2025-12-23T09:00:00+00:00")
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
    print("[PASS] fixture mixed sections, seasonal hours, dates and transfer limits")
    code, result = run("--name", "Dux Oval")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["suburb"] == "LABRADOR"
    print("[PASS] live Dux Oval section")


if __name__ == "__main__":
    main()
