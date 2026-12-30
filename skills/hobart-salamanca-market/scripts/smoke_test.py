#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from datetime import date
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
    page = (FIXTURES / "market.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)) as fetch:
        assert invoke("--name", " ")[0] == 2 and not fetch.called
        with patch.object(cli, "today", return_value=date(2025, 1, 5)):
            code, data = invoke("--site", "plaza 3")
            assert not code and data["meta"]["date_relative_to_hobart"] == "past"
            assert data["meta"]["listed"] == 3 and data["meta"]["returned"] == 2
            assert data["meta"]["map_pdf"].endswith("example-market-map.pdf")
            assert data["results"][0]["link"] is None
        code, data = invoke("--name", "& co")
        row = data["results"][0]
        assert not code and row["site"] == "12.13" and row["link"].endswith("/Find-a-stall/Example")
        assert invoke("--site", "12")[0] == 2 and invoke("--name", "missing")[0] == 2
        for bad in ("", page[:-10], page.replace("4 January", "5 January"), page.replace("Site #", "Address"),
                    page.replace("12.13", "").replace("Plaza 3", "TBC"), page.replace("</tr>", "", 1),
                    page.replace("</html>", '<a rel="next">Next</a></html>')):
            fetch.return_value = bad.encode(), "text/html", cli.URL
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
    assert data["meta"]["listed"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
