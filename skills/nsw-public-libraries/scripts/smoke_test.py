#!/usr/bin/env python3
"""Offline snapshots and a bounded live branch check."""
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

    def page(records):
        return ('<html><meta property="article:modified_time" content="Tue, 06/30/2026 - 14:48">'
                '<script>{"features":' + json.dumps(records) + '}</script></html>')

    query = ("--search", "Albury City")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "read_page") as fetch, \
            patch.object(cli, "MIN_LOCATIONS", 4):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        for args in ((), ("--search", " "), ("--search", "23"), ("--bbox", "1,nan,3,4")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = page(sample)
        code, result = run(*query)
        assert code == 0 and result["meta"]["directory_count"] == 4 and result["meta"]["total_count"] == 1
        assert result["meta"]["latest_data"] == "2026-06-30T14:48"
        assert result["results"][0]["address"] == "Ground Floor, Northpoint Tower, Griffith Road"
        assert run("--search", "3564")[1]["results"][0]["state"] == "VIC"
        code, geo = run("--search", "Zetland", "--bbox", "151,-34,152,-33", "--format", "geojson")
        assert code == 0 and geo["features"][0]["geometry"]["coordinates"] == [151.203431, -33.906376]
        assert run("--search", "unknown")[0] == 2
        assert run(*query, "--bbox", "144,-38,145,-37")[0] == 2
        inactive = page(sample).replace("<script>", "<!--<script>").replace("</script>", "</script>-->")
        for bad in ("", inactive, page(sample)[:-10], page(sample[:1]), page(sample + sample), page([]),
                    page(sample).replace("postal-code", "code"),
                    page(sample).replace("/libraries-list/", "/other/"), page(sample).replace("-36.04", "27.04")):
            fetch.return_value = bad
            assert run(*query)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture map, last modified, errors and filters")
    code, data = run("--search", "Newcastle")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"]
        print("[PASS] live library directory", data["meta"]["directory_count"])
