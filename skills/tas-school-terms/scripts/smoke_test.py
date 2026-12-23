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
    page = (FIXTURES / "calendar.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        code, data = invoke()
        assert not code and data["meta"]["years"] == [2027, 2028]
        first, second = data["results"]
        assert first["periods"][4]["start"] == first["professional_learning_days"][1]["date"] == "2027-07-19"
        assert first["professional_learning_days"][2] == dict(date="2027-10-22", school_years="K-10", region="South only")
        assert "Monday 25 January" in first["teacher_dates"] and "exam dates" in first["college_note"]
        assert second["periods"][1]["end"] == "2028-05-02" and second["professional_learning_days"] is None
        assert invoke("--year", "2028")[1]["results"] == [second]
        assert invoke("--year", "2024")[0] == 2
        for bad in ("", page[:-10], page.replace("19 July –", "20 July –"),
                    page.replace("Term 2 Holiday", "Term 4 Holiday"), page.replace("Colleges", "Pupils"),
                    page.replace("2028 School", "School"), page.replace("Region", "Date"), page.replace("Friday, 11", "Monday, 11"),
                    page.replace("2027 Professional", "2029 Professional"), page.replace("K-12", ""),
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
    print("[PASS] fixture: calendar ranges, filters and failures")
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
