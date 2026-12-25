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
    page = (FIXTURES / "visits.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        assert invoke("--town", " ")[0] == 2 and not fetch.called
        code, data = invoke("--town", "sample town")
        meta = data["meta"]
        assert not code and meta["listed"] == 4 and meta["returned"] == 3 and meta["unknown_year_returned"] == 1
        assert "latest_data" not in meta and "past" in meta["warning"]
        first, second, third = data["results"]
        assert first["year"] is first["start_date"] is first["end_date"] is None
        assert first["start_day"] == "20 July" and second["end_date"] == "2024-02-29"
        assert third["start_date"] == "2024-03-20"
        assert invoke("--town", "Unknown")[0] == 2
        for bad in ("", page[:-10], page.replace("2024 dates", "2025 dates"), page.replace("2024 dates:", ""),
                    page.replace("29 February", "30 February"), page.replace("24 July", "19 July"),
                    page.replace("20 March", "28 February"), page.replace("</li>", "", 1),
                    page.replace("2024</li>", "</li>"), page.replace("24 July", "24 July (cancelled)"),
                    page.replace("</html>", '<a rel="next">Next</a></html>')):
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
