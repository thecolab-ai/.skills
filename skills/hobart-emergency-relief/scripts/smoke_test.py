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


def response(page, url=cli.URL):
    return page.encode(), "text/html", url


def check_fixture():
    page = (FIXTURES / "relief.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(page)):
        code, data = invoke("--place", "VAN")
        assert code == 0 and data["meta"]["listed"] == 5 and len(data["results"]) == 2
        assert data["meta"]["schedule_date"] is None and "only" in data["meta"]["food_pack_access"]
        assert "3pm – 4pm Monday" in data["results"][0]["listing"]
        assert "Lunch" in invoke("--place", "moonah")[1]["results"][0]["listing"]
        assert "By appointment" in invoke("--place", "Oatlands")[1]["results"][0]["listing"]
        assert invoke("--place", "Unknown")[0] == 2 and invoke("--place", " ")[0] == 2
    damaged = page.replace("2pm at Example Hall", "unknown at Example Hall")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(damaged)):
        assert invoke()[1]["meta"]["skipped"] == ["Hobart Office"]
    for bad in ["", page[:-12],
                page.replace("Moonah Office", "New Office"), page.replace("emergency food packs", ""),
                page.replace("<h3>Locations", '<a rel="next">Next</a><h3>Locations'),
                page.replace("<p>Oatlands</p>", ""), page.replace("0000 0000", "")]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(bad)):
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
    assert data["meta"]["faq"]
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
