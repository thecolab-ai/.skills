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
    template = (FIXTURES / "schedule.html").read_text()
    today = cli.datetime.now(cli.ZoneInfo(cli.ZONE)).date()
    page = template.replace("DATE", today.strftime("%d %B %Y"))
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, data = invoke()
        assert not code and data["meta"]["listed"] == 4
        assert data["meta"]["latest_data"] == today.isoformat()
        assert data["meta"]["embedded_notices"] == ["Closure Priority delayed."]
        assert len(data["meta"]["additional_years_search"]) == 2
        assert data["results"][-1]["description"] is None
        assert data["results"][-1]["price"] == "$2.00 (GST inclusive)"
        code, data = invoke("--search", "PRIORITY")
        row, = data["results"]
        assert not code and row["price"] == "$10.20 plus $3.00" and row["description"] == "Example Approved only"
        assert invoke("--search", "other")[0] == 2 and invoke("--search", " ")[0] == 2
    for bad in ("", page[:-12], template.replace("DATE", "1 July 2200"),
                page.replace("Description", "Rate"), page.replace("$3.00", ""), page.replace("<td>", "<th>"),
                page.replace("Registration fees", "Changes"), page.replace("notice-msg\">", 'notice-msg">bad'),
                page.replace("</html>", '<a rel="next">Next</a></html>'),
                page.replace("</html>", "<a class='next' href='?page=2'>More</a></html>")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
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
