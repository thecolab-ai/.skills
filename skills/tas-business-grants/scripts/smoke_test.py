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
    page = (FIXTURES / "finder.html").read_text()
    detail = (FIXTURES / "program.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, data = invoke()
        row, = data["results"]
        assert code == 0 and row["funding_types"] == ["Grant", "Loan"]
        assert row["title"] == "Example & partners" and row["program"] == "sample-program"
        assert invoke("--page", "0")[0] == 2 and invoke("--page", "2")[0] == 2
        assert invoke("--search", "unmatched")[0] == 6 and invoke("--program", "../a")[0] == 2
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("1 - 1 of 1", "11 - 11 of 11")):
        code, data = invoke("--page", "2")
        assert code == 0 and not data["meta"]["paging_complete"] and data["meta"]["next_page"] is None
        assert invoke()[0] == 6
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("1 - 1 of 1", "0 - 0 of 0")):
        assert invoke()[0] == 2
    with patch.object(cli.nzfetch, "fetch_text", return_value=detail):
        code, data = invoke("--program", "sample-program")
        assert code == 0 and data["meta"]["latest_data"].endswith("+11:00")
        assert data["results"][0]["published_text"][-3:] == ["Up to $150.", "Key dates", "Ongoing."]
    for bad in ["", page[:-9], page.replace("1 - 1 of 1", "1 - 2 of 2"),
                page.replace("result__title", "renamed"), page.replace("www.business.tas.gov.au", "example.org")]:
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    for bad in [detail.replace("2026-", "2999-"), detail.replace("sample-program", "unknown"), detail[:-10]]:
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert invoke("--program", "sample-program")[0] == 6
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
    assert data["meta"]["listed"] >= len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
