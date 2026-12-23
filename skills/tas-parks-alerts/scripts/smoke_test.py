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
    page = (FIXTURES / "alerts.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        code, data = invoke()
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["paging_complete"]
        first, second = data["results"]
        assert first["applies_from"] == "2027-01-11" and first["until"] == "2027-05-11"
        assert first["message"] == "Bridge & road works"
        assert data["meta"]["latest_data"] == "2026-12-21T09:03"
        assert second["last_reviewed"] == "2026-07-01T13:22"
        assert second["locations_affected"] is None and second["until"] is None
        assert invoke("--search", "sample park")[1]["results"] == [first]
        assert invoke("--search", "BEACH")[1]["results"] == [second]
        assert invoke("--search", "missing")[0] == 2
        assert invoke("--search", " ")[0] == 2
        for bad in ("", page[:-20], page.replace("Applies from", "Applies", 1),
                    page.replace("11/5/2027", "11/5/2026"), page.replace("Last reviewed", "Changed", 1),
                    page.replace("Show more/less", 'Next page', 1), page.replace("Sample Beach", "")):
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
