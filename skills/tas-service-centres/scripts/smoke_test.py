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
    page = (FIXTURES / "centre.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        assert invoke("--town", " ")[0] == 2 and not fetch.called
        assert invoke("--town", "Bay")[0] == 2
        code, data = invoke("--town", "example bay")
        assert not code and data["meta"]["latest_data"] == "2026-03-04T07:11:36+11:00"
        row, = data["results"]
        assert row["regular_hours"] == "Monday 9am - noon and 1pm - 4pm"
        assert row["service_note"] == "Service note"
        assert row["displayed_notices"] == ["Future change"] and "Old closure" not in str(data)
        fetch.return_value = page.replace("display:none", "display:block")
        assert invoke()[1]["results"][0]["displayed_notices"] == ["Old closure", "Future change"]
        for bad in ("", page[:-10], page.replace("have 1", "have 2"), page.replace("name=", "id="),
                    page.replace("display:none", "visibility:hidden"), page.replace("Phone:", "Call:"),
                    page.replace("</style>", "#examplebay_closure_short{display:block;}</style>"),
                    page.replace("</html>", '<a rel="next">Next</a></html>'),
                    page.replace("examplebay_closure_full", "other_closure_full")):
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
