#!/usr/bin/env python3
"""Exercise sample parking details and check the council directory."""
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
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "car.html").read_text()
    with patch.object(cli, "fetch_text", return_value=page):
        code, data = invoke()
        m = data["meta"]
        assert not code and m["returned"] == m["total"] == 3 and not m["partial"] and m["paging_complete"]
        assert "Only on 1 January 2000" in m["notices_and_free_parking"]
        assert m["parking_machines"][0] == "1-hour machines: $6 per hour"
        assert "unclear" in data["results"][0]["warning"]
        assert "Top floor only" in data["results"][0]["details"][-1]
        assert invoke("--name", "HALL")[1]["results"][0]["details"] == ["$9.00 per day", "9am to 4pm"]
        assert len(invoke("--name", "aquatic")[1]["results"]) == 1
        assert invoke("--name", "missing")[0] == invoke("--name", " ")[0] == 2
    for bad in ("", page[:-10],
                '<a href="?p=2" rel="nofollow NEXT">More</a>' + page,
                '<a href="?page=2">Next</a>' + page,
                page.replace("FREE parking", "Other"), page.replace("machines: $6", "machines: "),
                page.replace("<h3>Memorial Hall</h3>", ""), page.replace("<h3>", "<h4>"),
                page.replace("<h1>", '<a rel = "next">Next</a><h1>'), '<link rel="next">' + page):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    for bad in (page.replace("$2.50", "<del>$2.50</del>"), page.replace("$2.50", "$2.5"),
                page.replace("7am to 5:30am", "unknown")):
        with patch.object(cli, "fetch_text", return_value=bad):
            code, data = invoke()
            assert not code and data["meta"]["partial"] and data["meta"]["returned"] == 2
            assert data["meta"]["skipped"] == ["Sample"]
            assert invoke("--name", "Sample")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli, "fetch_text", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: locations, filters, partial and error handling")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["total"] == len(data["results"]) + m["skipped_count"]
    assert all(r["details"] and r["name"] for r in data["results"])
    print(f"[PASS] live: {m['returned']} rows, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
