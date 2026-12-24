#!/usr/bin/env python3
"""Offline date rollover, missing listings and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, failure=None, day="today"):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2024, 12, 31, 0, 5)
        code = cli.main([day, *args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    else:
        clock.now.assert_called_once_with(cli.NZ)
    return data


def checks():
    check_fixture()
    data = invoke("--title", "sámple")
    assert data["meta"]["total"] == data["meta"]["returned"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2024-12-31"
    empty = invoke(day="tomorrow")
    assert empty["results"] == [] and empty["meta"]["latest_data"] == "2025-01-01"
    assert "No session times listed" in empty["meta"]["warning"]
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE), patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2024, 12, 31, 0, 5)
        assert_empty_text(cli.main, ["tomorrow"], "Screenings are unknown.")
    notice = '<h4 class="no-sessions-title">Sorry! Session times for this date are not available yet.</h4>'
    for bad in (f"<!--{notice}-->", f"<template>{notice}</template>", notice.replace("<h4", "<h4 hidden"),
                notice + "<p>Sessions failed to load</p>", notice + "<div>", ""):
        invoke(day="tomorrow", expected=6, page=SAMPLE.replace(notice, bad))
    link = '<a class="next" href="/more">2</a></html>'
    invoke(day="tomorrow", expected=6, page=SAMPLE.replace("</html>", link))
    invoke(expected=6, page=SAMPLE.replace("</html>", link))
    panel = SAMPLE.split('<div id="tomorrow-tab"')[0]
    late = panel.replace("Tue 31st", "Mon 30th") + '<div id="tomorrow-tab"></div>'
    late += panel.replace('id="today"', 'id="tomorrow"') + '<div id="choose-a-day-tab"></div></html>'
    assert invoke(page=late)["results"] == data["results"]
    late_empty = late.split('<div id="tomorrow-tab">')[0] + '<div id="tomorrow-tab">' + SAMPLE.split(
        '<div id="tomorrow-tab">')[1].replace("Wed 1st Jan 2025", "Tue 31st Dec 2024")
    assert invoke(page=late_empty)["results"] == []
    swap = SAMPLE.split('<div id="tomorrow-tab"')[0].replace("today", "tomorrow").replace(
        "Tue 31st Dec 2024", "Wed 1st Jan 2025").replace("12:00 PM", "12:00 AM")
    next_day = invoke(day="tomorrow", page=swap + '<div id="choose-a-day-tab"></div></html>')
    assert next_day["results"][0]["start"] == "00:00" and next_day["meta"]["latest_data"] == "2025-01-01"
    invoke(day="yesterday", expected=2)
    for title in ("", "missing"):
        invoke("--title", title, expected=2)
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("2024", "2023"), SAMPLE.replace("Tue", "Wed"),
                SAMPLE.replace("9:30 AM", "12:00 PM"), SAMPLE.replace("12:00 PM", "13:15 PM"),
                SAMPLE.replace("whatson-title", "moon_late", 1),
                SAMPLE.replace("movie-title", "name"), SAMPLE.replace("session-container", "times", 1),
                SAMPLE.replace("pg-nz", "missing"), SAMPLE.replace("Book Seats", "Cancelled", 1),
                SAMPLE.replace("alice.co.nz/movies", "example.org/movies"),
                SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(expected=6, page=bad)
    invoke(expected=4, failure=cli.nzfetch.Blocked("403"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("local dates, rollover, badges, missing sessions and invalid data")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
