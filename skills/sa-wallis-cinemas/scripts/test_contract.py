#!/usr/bin/env python3
"""Offline movie listings, date, schema and transport checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 23, 15, tzinfo=tz)


def invoke(*args, page=PAGE, failure=None, code=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", return_value=page,
            side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--day", "1", *args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert not data["results"] and data["error"]["code"] == code
    return data


def checks():
    fixture()
    data = invoke("--cinema", "mt barker", "--film", "a &")
    assert data["results"][0]["time"] == "13:20"
    assert data["meta"]["latest_data"] == "2026-12-24" and data["meta"]["paging_complete"]
    assert data["meta"]["total_sessions"] == 2 and data["meta"]["matched_sessions"] == 1
    assert invoke("--film", "Sample")["results"][0]["zone"] == "Australia/Melbourne"
    empty = (SKILL / "tests/fixtures/no-films.html").read_text()
    for args in ((), ("--cinema", "Mildura", "--film", "Sample")):
        data = invoke(*args, page=empty)
        assert data["results"] == [] and "error" not in data
        meta = data["meta"]
        assert meta["total_sessions"] == meta["matched_sessions"] == 0 and meta["paging_complete"]
        assert meta["latest_data"] == "2026-12-24" and "No more films scheduled" in meta["note"]
    for offset, expected in (("0", "2026-12-23"), ("6", "2026-12-29")):
        assert invoke("--day", offset, page=empty)["meta"]["latest_data"] == expected
    for bad in (empty[:-15], empty.replace("Fri 25 Dec", "Thu 24 Dec"),
                empty.replace("No more films scheduled", "Loading"),
                empty.replace("<br />", '<div class="session-date-wrapper"></div>'),
                empty.replace("<br />", '<div class="session-movie"></div>'),
                PAGE.replace("<body>", empty.split('<div class="row icon-row">')[0])):
        invoke(page=bad, code=6)
    invoke("--day", "7", code=2)
    invoke("--cinema", "North", code=2)
    invoke("--film", "XYZ", code=2)
    invoke("--film", " ", code=2)
    invoke("--day", "2", code=6)
    for page in ("", PAGE[:-20], PAGE.replace("13:20PM", "11:20AM"), PAGE.replace("data-session-date", "date"),
                 PAGE.replace('data-cinema="Mildura"', 'data-cinema="Glenelg"'), PAGE.replace("booking-link", "link"),
                 PAGE.replace("session-date-wrapper", "new"), PAGE.replace(">Sample<", ">Other<"),
                 PAGE.replace('title="Closed Caption"', ""), PAGE.replace("2026-12-24", "2025-12-24"),
                 '<html>No more films scheduled for the selected day<div class="icon-row"></div></html>'):
        invoke(page=page, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
