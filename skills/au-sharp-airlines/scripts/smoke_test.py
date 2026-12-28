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
    sample = (FIXTURES / "timetable.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", cli.URL + "/old")):
        assert invoke()[0] == 6
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 12)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", cli.URL + "/")):
            code, data = invoke("--route", "meb-fls")
            assert code == 0 and data["meta"]["latest_data"] == "2026-12-01"
            first, second = data["results"][0]["flights"]
            assert first["weekly"] == ["Mon"] and first["selected_dates_only"] == ["Sat"]
            assert second["via"] == "Burnie" and second["arrival"] == "17:15"
            assert "19 Dec" in data["results"][0]["exceptions"]
            assert invoke("--route", "MEL-FLS")[0] == 2
        for bad in ["", sample[:-9], sample.replace("Thu", "Fri"), sample + "<a rel=next>", sample.replace("Operates", "Other"),
                    sample.replace("Extra flights", ""), sample.replace('class="dir"', 'class="x"'),
                    sample.replace("</html>", '<a rel="next">Next</a></html>')]:
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)):
                assert invoke()[0] == 6
        clock.now.return_value = cli.datetime(2027, 1, 1)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", cli.URL + "/")):
            assert "expired" in invoke()[1]["meta"]["warning"]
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
    assert data["meta"]["listed"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
