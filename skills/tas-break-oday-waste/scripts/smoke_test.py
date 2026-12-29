#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "stations.html").read_text()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 24, tzinfo=cli.timezone.utc)
        with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
            code, data = invoke("--town", "one")
            assert code == 0 and data["meta"]["listed"] == 6 and len(data["results"]) == 1
            row = data["results"][0]
            assert row["accepted"] == ["Sand (approval required)", "Books & paper"]
            assert row["not_accepted"] == ["Metal"] and row["eftpos"] is None
            assert "except" in row["hours"] and "remove the rim" in data["meta"]["station_notices"]
            assert invoke("--town", "Two")[1]["results"][0]["eftpos"] is True
            assert invoke("--town", "Not here")[0] == invoke("--town", " ")[0] == 2
            for bad in ["", page[:-10], page + 'rel="next"', page + '<a href="/two"><span>Next</span></a>',
                        page.replace("NOT ACCEPTED", "Other"),
                        page.replace("2026", "2028"),
                        page.replace("<td>Six", "<td>Five"), page.replace("remove the rim", ""),
                        page.replace("are available", "are not available"), page.replace("Metal", "")]:
                fetch.return_value = bad
                assert invoke()[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
