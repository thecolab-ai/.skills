#!/usr/bin/env python3
"""Test two trimmed daily boards and one live park."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(park):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([park, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        assert invoke("auckland")[0] == 2 and not fetch.called
        for park, count in (("rotorua", 10), ("queenstown", 6)):
            page = (FIXTURES / (park + ".html")).read_text()
            url = "https://" + cli.HOSTS[park] + "/opening-hours/"
            fetch.return_value = page.encode(), "text/html", url.rstrip("/")
            code, data = invoke(park)
            assert not code and data["meta"]["local_date"] == "2026-12-24"
            assert count == len(data["results"]) == data["meta"]["total"]
            assert data["results"][0]["page_badge"] == "Closed"
            assert data["results"][0]["published_hours"].startswith("9:00am")
            if park == "rotorua":
                assert "holiday blackout" in data["results"][3]["published_hours"]
                assert "booking required" in data["results"][6]["published_hours"]
            else:
                assert "0:15am" in data["results"][3]["published_hours"]
                assert "last run" in data["meta"]["notice"]
            fetch.return_value = page.encode(), "text/html", url.replace("opening-hours/", "")
            assert invoke(park)[0] == 6
            fetch.return_value = ('<link rel = "alternate next" href="?page=2">' + page).encode(), "text/html", url
            assert invoke(park)[0] == 6
            for bad in ("", page.replace("Gondola", "Luge", 1), page.replace("_openHours\"", "_absent\""),
                        page.replace("24 December", "22 December"), page.replace("_openHours", "_changed"),
                        page.replace("_viewAllLink", "_new"), page + '<a rel="next">'):
                fetch.return_value = bad.encode(), "text/html", url
                assert invoke(park)[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("queenstown")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: both parks, holiday closures, badges and errors")
    code, data = invoke("rotorua")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert data["meta"]["local_date"] and len(data["results"]) == 10
        print("[PASS] live Rotorua hours")
