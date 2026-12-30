#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
MAP = {"meta": {"count": 7}, "jsonapi": {"version": "1.1"},
       "data": [{"type": "snsw_location--mobile_store", "attributes": {"title": "Guyra"}}],
       "links": {"self": {"href": cli.COUNT}, "next": {"href": cli.COUNT + "&page%5Boffset%5D=1"}}}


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
    page = (FIXTURES / "visits.html").read_text()
    with patch.object(cli, "datetime", wraps=cli.datetime) as now, \
            patch.object(cli, "fetch_text", return_value=page) as fetch, \
            patch.object(cli, "fetch_json", return_value=MAP) as check:
        now.now.return_value = cli.datetime(2027, 3, 24, 14, tzinfo=cli.timezone.utc)
        code, data = invoke("bellingen")
        assert code == 0 and data["meta"]["listed"] == 7 and len(data["results"]) == 3
        assert data["results"][0]["past"] and data["results"][1]["date"] == "2027-06-09"
        assert not data["results"][1]["past"]
        assert invoke("Guyra")[1]["results"][0]["unusual_hours"]
        assert invoke("2537")[1]["results"][0]["town_postcodes"] == ["2535", "2537"]
        assert len(invoke("Tuross Head")[1]["results"]) == 2
        assert invoke("unknown")[0] == invoke(" ")[0] == 2
        for bad in ["", page[:-10], page + 'rel="next"', page.replace("Venue", "Address"),
                    page + '<link rel = "nofollow NEXT" href="?p=2">',
                    page.replace("2026", "2028"),
                    page.replace("Wednesday", "Monday"), page.replace("1am", "4pm")]:
            fetch.return_value = bad
            assert invoke("Guyra")[0] == 6
        fetch.return_value = page
        for count in [{}, dict(MAP, meta={"count": 6}), dict(MAP, meta={"count": 8}),
                      dict(MAP, links={"self": MAP["links"]["next"]}), dict(MAP, errors=[{}]),
                      dict(MAP, data=[]), {"meta": {"count": 7}}]:
            check.return_value = count
            assert invoke("Guyra")[0] == 6
        check.side_effect = cli.nzfetch.FetchError("down")
        assert invoke("Guyra")[0] == 5
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli, "fetch_text", side_effect=exc):
            code, data = invoke("Brewarrina")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("Brewarrina")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] >= data["meta"]["returned"] == len(data["results"])
    if not data["results"]:
        assert data["meta"]["listed"] == 0 and "No visits listed" in data["meta"]["warning"]
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
