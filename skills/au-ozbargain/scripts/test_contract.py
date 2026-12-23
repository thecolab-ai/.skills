#!/usr/bin/env python3
"""Offline CLI and feed failure tests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import run_contract_test


def check(args, code, source=smoke_test.XML):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = smoke_test.NOW
        if isinstance(source, Exception):
            fetch.side_effect = source
        else:
            fetch.return_value = source
        with redirect_stdout(out):
            assert cli.main([*args, "--json"]) == code
        assert fetch.call_count == (0 if code == 2 else 1)
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    smoke_test.fixtures()
    xml = smoke_test.XML
    assert check(["--feed", "new"], 0)["meta"]["feed_count"] == 2
    front = xml.replace("/deals/feed", "/feed")
    assert check(["--feed", "front", "--query", "computing"], 0, front)["meta"]["match_count"] == 1
    assert check(["--query", "nonexistent"], 0)["results"] == []
    check(["--feed", "unknown"], 2)
    check(["--query", "  "], 2)
    for malformed in (
        xml[:-10], front, xml.replace("item>", "entry>"),
        xml.replace("votes-pos", "upvotes", 1), xml.replace("990164", "990166"),
        xml.replace("+11:00", ""), xml.replace("2026", "2025"),
        xml.replace("</channel>", '<link rel="next"/></channel>'),
        xml.replace("pubDate", "published"), "<html>blocked</html>",
    ):
        check([], 6, malformed)
    check([], 5, cli.nzfetch.FetchError("timeout"))
    check([], 4, cli.nzfetch.Blocked("blocked"))
    limited = check([], 4, cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
