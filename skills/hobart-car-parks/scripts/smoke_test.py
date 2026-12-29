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


def response(page, park="central"):
    url = cli.BASE + "/" + cli.PARKS[park].replace(" ", "-") + "-Car-Park"
    return page.encode(), "text/html", url


def check_fixture():
    page = (FIXTURES / "park.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(page)) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, data = invoke("central")
        assert not code and "latest_data" not in data["meta"]
        row = data["results"][0]
        assert row["regular_hours"]["Friday"]["closes"] == "17:30"
        assert row["public_holiday_opening"] == "Closed unless signed otherwise"
        assert row["height_limit_metres"] == 1.8
        assert row["fees_aud"]["standard"][0] == dict(duration="0-1 hours", cars="$1", motorcycles="Free")
        assert row["fees_aud"]["sundays_and_public_holidays"]["maximum"] == "$9"
        fetch.return_value = response(page.replace("$4", ""))
        assert invoke("central")[1]["meta"]["skipped"] == ["Standard fees / 3-4 hours", "Standard fees / 4-5 hours"]
        fetch.return_value = response(page, "argyle")
        assert invoke("argyle")[0] == 6
        for bad in ("", page[:-10], page.replace("Motorcycles", "Vehicles"), page.replace("8+ hours", "9+ hours"),
                    page.replace("Wednesday", "Friday"), page.replace("closed", "open"),
                    page.replace("Maximum", "Minimum"), page.replace("Free", ""),
                    page.replace("</html>", '<a rel="next">Next</a></html>')):
            fetch.return_value = response(bad)
            assert invoke("central")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            code, data = invoke("central")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("centrepoint")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] == len(data["results"]) > 0
    row = data["results"][0]
    assert len(row["regular_hours"]) == 7
    assert row["vehicle_entry"] and row["ev_charging"] and row["parking_bays"] > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
