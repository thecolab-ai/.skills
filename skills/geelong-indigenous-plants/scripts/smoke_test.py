#!/usr/bin/env python3
"""Check plant labels, dimensions and paging."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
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
    info = dict(records_count=2, publisher=cli.OWNER, data_processed="2026-11-23T23:42:13+00:00")
    catalog = dict(dataset_id=cli.SLUG, metas={"default": info})
    query = ("--zone", "Lower Rear Dune Communities", "--limit", "1")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "MIN_PLANTS", 2), \
            patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        for args in ((), ("--name", " "), (*query, "--offset", "-1")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [catalog, sample] * 4
        code, result = run(*query)
        assert not code and result["meta"]["next_offset"] == 1
        assert result["results"][0]["nursery_special_order"] is None
        last = run(*query, "--offset", "1")[1]
        assert last["meta"]["paging_finished"] and last["results"][0]["height_m"] == "1-1.5"
        assert run("--nursery", "Sample Nursery", "--trait", "Salt tolerant")[1]["results"][0]["common_name"] == "Marsh Saltbush"
        assert run("--name", "sweet")[1]["results"][0]["botanical_name"] == "Acacia suaveolens"
        for key in ("--name", "--zone", "--nursery", "--trait"):
            fetch.side_effect = [catalog, sample]
            assert run(key, "unknown")[0] == 2
        a, b = sample
        for bad in ([], [a], [b, b], [{}, {}]):
            fetch.side_effect = [catalog, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime(2029, 4, 1, tzinfo=timezone.utc)
        fetch.side_effect = [catalog, sample]
        assert "366 days" in run(*query)[1]["meta"]["warning"]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture plant dimensions, dates, coverage and failures")
    code, data = run("--name", "Atriplex paludosa")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"][0]["botanical_name"] == "Atriplex paludosa"
        print("[PASS] live indigenous plants", data["meta"]["latest_data"])
