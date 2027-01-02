#!/usr/bin/env python3
"""Offline source fixtures and a bounded live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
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


def replies(page, extra):
    return [(page.encode(), "text/html", cli.URL), (extra.encode(), "text/html", cli.WATERFRONT)]


def check_fixture():
    page = (FIXTURES / "notices.html").read_text()
    extra = ("<html><h1>Hobart Waterfront summer road closures</h1><h2>December</h2>"
             "<h2>New Years Eve</h2><p><strong>1 pm to 1 am</strong></p></html>")
    # On its final day the New Year's Eve notice has yet to expire.
    fixture_now = datetime(2027, 1, 1)
    with (patch.object(cli, "datetime", wraps=datetime) as clock,
          patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies(page, extra))):
        clock.now.return_value = fixture_now
        code, data = invoke()
        assert code == 0 and data["meta"]["listed"] == 3
        first, second, third = data["results"]
        assert "Sample Lane | Example Road" in first["location"]
        assert first["issues"][0].startswith("Times differ")
        assert "Dates out of order" in second["issues"] and "Wednesday disagrees" in second["issues"][0]
        assert third["issues"] == ["No complete calendar dates"]
    assert cli.warnings("14 June", fixture_now.date())[0].startswith("Year omitted")
    assert cli.warnings("31 June 2026", fixture_now.date())[0].startswith("Invalid")
    assert "All fully dated references have passed" in cli.warnings("31 December 2026", fixture_now.date())
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies(page, extra) * 2):
        assert invoke("--search", "unknown")[0] == 2
        assert invoke("--search", "ship")[1]["meta"]["returned"] == 1
    for bad in ("", page[:-10], page.replace("Details", "Info"),
                page.replace("</html>", '<a rel="next">2</a></html>')):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)):
            assert invoke()[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies(page, "<html></html>")):
        assert invoke()[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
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
    assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"] and data["results"]
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
