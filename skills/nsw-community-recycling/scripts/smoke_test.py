#!/usr/bin/env python3
"""Check NSW recycling centre listings and one live page."""
import html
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
    def page(records):
        pins = html.escape(json.dumps(records))
        return f'<div data-crc-pins="{pins}"></div><time datetime="2026-06-19">Updated 19 June 2026</time></html>'

    query = ("--place", "artarmon", "--item", "paint")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_page") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+11:00")
        for args in (("--council", " "), ("--offset", "-1"), ("--bbox", "2,3,1,1")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = '<a href="?page=2" rel="nofollow NEXT">More</a>' + page(sample)
        assert run()[0] == 6
        fetch.return_value = '<div data-rel="next"></div>' + page(sample)
        assert run()[0] == 0
        fetch.return_value = page(sample).replace("[{", "[{&quot;id&quot;: &quot;other&quot;,", 1)
        code, result = run()
        assert code == 0 and result["meta"]["skipped_count"] == 1
        assert result["results"][0]["id"] == "2796"
        fetch.return_value = page(sample)
        code, result = run(*query, "--format", "geojson")
        assert code == 0 and result["meta"]["total_count"] == 1
        feature = result["features"][0]
        assert feature["geometry"]["coordinates"] == [151.187487, -33.814854]
        assert "Closed on public holidays" in feature["properties"]["site_notes"]
        assert "Thu & Fri" in feature["properties"]["site_notes"]
        for args in (("--item", "unknown"), ("--council", "unknown"), ("--offset", "2")):
            assert run(*args)[0] == 2
        code, result = run("--limit", "1", "--offset", "1")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["results"][0]["id"] == "2796"
        first, second = sample
        assert cli.notes("<ul><li><em>Limit</em> < 10</li><li><span>Open</span> > 8</li></ul>") == "Limit < 10\nOpen > 8"
        fetch.return_value = page(sample).replace("2026-06", "2024-06")
        code, old = run(*query)
        assert not code and "2024-06-19" in old["meta"]["warning"]
        for value in ("", None, "<p></p>"):
            fetch.return_value = page([first, dict(second, description=value)])
            code, result = run(*query)
            assert not code and result["meta"]["partial"] and "2796" in result["meta"]["warning"]
            assert run()[1]["results"][1]["site_notes"] is None
            code, failure = run("--place", "unknown")
            assert code == 6 and "2796" in failure["error"]["message"]
        fetch.return_value = page([first, {}, second, second])
        code, result = run(*query)
        assert not code and "Skipped 3" in result["meta"]["warning"]
        for bad in ('<link rel="next">' + page(sample), page([first, first]), page([{}]), page([dict(second, household_items=[])]),
                    page(sample).replace("2026-06", "2027-06"), page(sample)[:-9], "<html>blocked</html>"):
            fetch.return_value = bad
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
    print("[PASS] fixture household items, site notes, map points and truncated directory")
    code, result = run("--council", "Albury", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and "Albury" in result["results"][0]["council"]
    print("[PASS] live EPA recycling centre and council")


if __name__ == "__main__":
    main()
