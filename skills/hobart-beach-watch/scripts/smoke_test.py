#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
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


def check_fixture():
    page = (FIXTURES / "beach.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 20)
        assert invoke("--site", " ")[0] == 2 and not fetch.called
        assert invoke("--site", "nowhere")[0] == 2
        code, data = invoke("--site", "EXAMPLE")
        assert not code and data["meta"]["latest_data"] == "2026-12-20"
        row, = data["results"]
        assert row["pollution_forecast"] == "Likely" and row["weekly_result"] == "Pass"
        assert row["sample_date"] == "2026-12-11" and row["long_term_rating"] == "Fair"
        for bad in ("", page[:-10], page.replace("now open", "closed"), page.replace("1 swimming", "2 swimming"),
                    page.replace("20 December", "19 December"), page.replace("11 Dec", "21 Dec"),
                    page.replace("Pollution likely", "Pollution unlikely"), page.replace("Pass", "Fail", 1),
                    page.replace("Long-term rating", "Forecast", 1), page.replace("marker_beach", "marker_bay"),
                    page.replace("</html>", '<a rel="next">Next</a></html>')):
            fetch.return_value = bad
            assert invoke()[0] == 6
        fetch.return_value = page.replace("20 December", "20 April")
        clock.now.return_value = datetime(2026, 4, 20)
        assert invoke()[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    if datetime.now(cli.ZoneInfo(cli.ZONE)).month not in (12, 1, 2, 3):
        print("[SKIP] live: outside the monitoring season")
        return 0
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
