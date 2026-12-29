#!/usr/bin/env python3
"""Check published date ranges, special times, appointment rules and pending schedules."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/clinics.html").read_text()


def sample(*args, page=PAGE, redirect=""):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", cli.URL + redirect)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.NZ)
        return cli.lookup(args)


def fixtures():
    data = sample()
    m = data["meta"]
    assert m["updated_days_ago"] == 5 and not m["partial"] and m["paging_complete"]
    assert "0800 693 277" in m["notes"][-1]
    first, second, third = data["results"]
    assert first["time_heading"] == "9am to 2:15pm" and first["access"] == "Appointments"
    assert first["date_lines"][0] == "Monday 11 January (9am to 1:30pm)"
    assert len(first["date_lines"]) == 4 and first["date_lines"][-1] == "Tuesday 6 April"
    assert second["dates_pending"] and second["access"] == "Drop in clinic"
    assert not third["time_heading"] and "7 April to Thursday 8 April" in third["date_lines"][0]
    assert sample("--find", "Whangarei")["results"] == [second, third]
    assert sample("--find", "station")["results"] == [third]


if __name__ == "__main__":
    fixtures()
    print("[PASS] pending schedules, drop-ins and different hours on one date")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["returned"] and m["latest_data"]
        print("[PASS]", m["returned"], "clinics updated", m["latest_data"], "skipped", m["skipped"])
