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
    page = (FIXTURES / "board.html").read_text()
    stamp, _ = cli.parse(page)
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = stamp
        code, data = invoke("--road", "example")
        assert code == 0 and data["meta"]["listed"] == 1
        assert data["meta"]["latest_data"] == "2026-12-23T21:44"
        row, = data["results"]
        assert row["affected_location"] == "Example Road between A & B"
        assert row["authority"] is None and row["reviewed"] == "2026-12-23"
        assert row["restriction"] == "No Access" and row["expected_opening"] == "Review pending"
        assert invoke("--road", "Nowhere")[0] == 2
        assert invoke("--road", " ")[0] == 2
        clock.now.return_value = stamp.replace(day=24)
        assert invoke()[0] == 6
        clock.now.return_value = stamp
        for bad in ("", page[:-20], page.replace("Reason:", "Note:"),
                    page.replace(">No Access</span>", ">Access</span>"),
                    page.replace("No Access", "Open", 1), page.replace("Date Reviewed:", "next page"),
                    page.replace("23 December", "24 December"), page.replace("Works", "")):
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
