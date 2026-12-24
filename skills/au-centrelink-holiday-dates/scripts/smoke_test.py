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
    page = (FIXTURES / "holiday.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        args = ["--group", "allowances", "--reporting", "yes", "--normal-date"]
        assert invoke("--normal-date", "2026-12-22")[0] == 2
        assert invoke(*args, "2026-02-31")[0] == 2
        assert invoke("--group", "other")[0] == 2 and not fetch.called
        code, data = invoke(*args, "2026-12-22")
        assert not code and data["meta"]["listed"] == 8 and data["meta"]["returned"] == 1
        assert data["meta"]["latest_data"] == "2026-11-20"
        assert "Farm Household Allowance" in data["meta"]["payments"]["allowances"]
        row = data["results"][0]
        assert row["new_reporting_date"] == "2026-12-21" and row["next_payment_date"] == "2027-01-06"
        code, data = invoke("--group", "pension", "--reporting", "no", "--normal-date", "2026-12-24")
        assert not code and data["results"][0]["revised_payment_date"] == "2026-12-23"
        assert "normal_reporting_date" not in data["results"][0]
        assert invoke(*args, "2025-12-22")[0] == 2
        first = page[page.index("<tr><td>"):page.index("</tr>", page.index("<tr><td>")) + 5]
        for bad in ("", page[:-10], page.replace("If you have to report", "Unknown"),
                    page.replace("Normal payment date", "Normal reporting date"),
                    page.replace("Tuesday, 22", "Friday, 22", 1), page.replace(first, "", 1),
                    page.replace("Austudy", "", 1), page.replace("2026.", "unknown.", 1),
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
