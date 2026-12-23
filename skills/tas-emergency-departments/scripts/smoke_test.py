#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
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
    page = (FIXTURES / "card.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23, 11, 25, tzinfo=timezone.utc)
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, data = invoke("hobart")
        assert not code and data["meta"]["latest_data"] == "2026-12-23T22:10:00+11:00"
        row, = data["results"]
        assert row["activity"] == "Busy" and row["average_wait"] == "2 to 4 hours"
        assert row["cases"] == "non-critical" and row["averaging_period_hours"] == 2
        assert invoke("mersey")[0] == 6
        for bad in (page[:-10], page.replace("2 to 4 hours", ""), page.replace("non-critical", "critical"),
                    page.replace("10:10pm", "10:11pm"), page.replace(" busy\"", " normal\""),
                    page.replace(' aria-label="-"', ""), page.replace("</html>", '<a rel="next">Next</a></html>')):
            fetch.return_value = bad
            assert invoke("hobart")[0] == 6
        fetch.return_value = ""
        assert invoke("hobart")[0] == 4
        fetch.return_value = page
        for minute in (9, 41):
            clock.now.return_value = datetime(2026, 12, 23, 11, minute, tzinfo=timezone.utc)
            assert invoke("hobart")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke('hobart')
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke('mersey')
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
