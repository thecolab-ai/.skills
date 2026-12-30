#!/usr/bin/env python3
"""Exercise club paging and filters."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/clubs.html").read_text()
    card = sample[sample.index("<div data-centre-id"):sample.index("<div role")]
    first = sample.replace(card, card + card.replace("test-club", "another-club"))
    last = sample.replace("test-club", "final-club").replace("Example", "Final")
    last = last.replace("Next Page", "Previous Page").replace("_page=2", "_page=1")
    last = last.replace('<link rel="prerender" href="?ab18457a_page=1"/>', "")
    for final, code in ((cli.URL + "/?ab18457a_page=2", 0), (cli.URL, 6)):
        replies = [(first.encode(), "text/html", cli.URL), (last.encode(), "text/html", final)]
        with patch.object(cli, "SIZE", 2), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert run()[0] == code
    with patch.object(cli, "SIZE", 2), patch.object(cli, "fetch_reply") as fetch:
        assert run("--name", " ")[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [first, last]
        code, data = run("--name", "& final", "--address", "otara", "--centre", "test")
        assert code == 0 and data["meta"]["listed"] == 3 and data["meta"]["matches"] == 1
        assert data["meta"]["latest_data"] == "2026-12-21T19:28:03Z"
        assert data["meta"]["pages"] == [cli.URL, cli.URL + "?ab18457a_page=2"]
        assert data["results"][0]["club_url"].endswith("/final-club")
        fetch.side_effect = [first, last]
        assert run("--address", "missing")[0] == 2
        fetch.side_effect = [first, last.replace("address", "location")]
        code, data = run()
        assert code == 0 and data["meta"]["skipped_count"] == 1 and len(data["results"]) == 2
        for bad in ("", first, last.replace("2026", "2025"),
                    last.replace("final-club", "test-club"), last.replace("</html>", ""),
                    last.replace("Previous Page", "Next Page"), last.replace("2026", "2099")):
            fetch.side_effect = [first, bad]
            assert run()[0] == 6
        for bad in (sample, first.replace("_page=2", "_page=3"), first.replace("Next Page", "More")):
            fetch.side_effect = [bad]
            assert run()[0] == 6
        fetch.side_effect = [first, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture paging, filters, schema and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"] > 0
        assert data["meta"]["paging_complete"] and len(data["meta"]["pages"]) > 1
        print("[PASS] live clubs", data["meta"]["listed"])
