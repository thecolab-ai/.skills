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
    page = (FIXTURES / "lakes.html").read_text()
    day, _, rows = cli.parse(page, {"West Coast": 2})
    assert day.isoformat() == "2026-12-23"
    assert rows[0]["metres_from_full"] == "0.56" and rows[0]["comment"] is None
    assert rows[1]["metres_from_full"] == "0.00" and rows[1]["comment"] == "Spilling"
    with patch.object(cli, "REGIONS", {"West Coast": 2}), patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 24)
        with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
            code, data = invoke("--lake", "margaret")
            assert not code and data["results"] == rows[1:]
            assert data["meta"]["age_calendar_days"] == 1
            assert invoke("--lake", "missing")[0] == 2
            assert invoke("--region", "unknown")[0] == 2
            clock.now.return_value = cli.datetime(2026, 12, 25)
            assert invoke()[0] == 6
            clock.now.return_value = cli.datetime(2026, 12, 23)
            for bad in ("", page[:-20], page.replace("Metres from full", "Depth"),
                        page.replace("0.00", ""), page.replace("MARGARET", "BURBURY"),
                        page.replace("<table>", "Next page<table>"),
                        page[:page.rfind("<tr>")] + page[page.index("</tbody>"):]):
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
