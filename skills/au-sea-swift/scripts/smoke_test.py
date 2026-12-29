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
    page = (FIXTURES / "schedule.html").read_text()
    with patch.object(cli, "fetch_text", return_value=page):
        code, data = invoke("nt", "--destination", "island")
        assert code == 0 and data["meta"]["timezone"] == "Australia/Darwin"
        tab, = data["results"]
        row, = tab["voyages"]
        assert row["group"] == "Sample Island" and row["voyage_label"] == "EXAMPLE1"
        assert row["planned_arrival"] == "Thu 04/06" and row["updated_arrival"] == "No Service"
        assert tab["notes"] == "Sample note."
        assert invoke("nt", "--destination", "missing")[0] == 2 and invoke("nsw")[0] == 2
    short = page.replace("Darwin Depot", cli.DEPOTS["qld"]).replace('<th class="column-6">UPDATED ARRIVAL</th>', "")
    short = short.replace('<td class="column-6"></td>', "").replace('<td class="column-6">No Service</td>', "")
    with patch.object(cli, "fetch_text", return_value=short):
        code, data = invoke("qld")
        assert code == 0 and data["results"][0]["voyages"][0]["updated_arrival"] is None
    for bad in ["", page[:-10], page.replace("UPDATED ARRIVAL", "OTHER"), page.replace("column-3", "column-2", 1),
                page.replace("2026-", "2999-"), page.replace("TBA", ""), page.replace("mobile-title", "removed", 1),
                page + '<link rel = "nofollow NEXT" href="?p=2">',
                page.replace("</html>", '<a rel="next">Next</a></html>')]:
        with patch.object(cli, "fetch_text", return_value=bad):
            assert invoke("nt")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli, "fetch_text", side_effect=exc):
            code, data = invoke("nt")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("nt")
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
