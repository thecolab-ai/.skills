#!/usr/bin/env python3
"""Offline listing, time-window, error and repository checks."""
import contextlib
import io
import json
from datetime import datetime, timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/listing.html").read_text(encoding="utf-8")
NOW = datetime(2026, 1, 3, 22, tzinfo=cli.DARWIN)


def check_listing():
    check = TestCase()
    row, = cli.schedule(PAGE, NOW)
    assert row["window"] == "in progress" and row["work_order"] == "00123"
    assert row["streets"] == "Test St\nExample Rd" and row["impact"] == "Sample maintenance"
    assert row["scheduled_end"] == "2026-01-04T04:00:00+09:30"
    assert cli.schedule(PAGE, NOW - timedelta(days=14))[0]["window"] == "scheduled"
    assert cli.local_time(str(int(NOW.timestamp()))) == cli.local_time(str(int(NOW.timestamp()) * 1000)) == NOW
    for point in (NOW - timedelta(days=14, seconds=1), NOW + timedelta(hours=7)):
        with check.assertRaises(ValueError):
            cli.schedule(PAGE, point)
    for bad in ("", PAGE[:-10], PAGE.replace("outage-region", "other"),
                PAGE.replace("planned</span>", "unplanned</span>"), PAGE.replace("unresolved", "resolved"),
                PAGE.replace("22:00", "25:00"), PAGE.replace("= 14", "= 28"),
                PAGE.replace("</ul>", "<li>new format</li></ul>")):
        with check.assertRaises(ValueError):
            cli.schedule(bad, NOW)


def invoke(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["works", *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_cli():
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        clock.now.return_value = NOW
        code, data = invoke("--place", "test", "--service", "power")
        assert code == 0 and data["meta"]["matched"] == data["meta"]["total_planned"] == 1
        assert data["meta"]["paging_complete"] and data["results"][0]["region"] == "Darwin Rural"
        assert invoke("--place", "Nowhere")[0] == invoke("--service", "other")[0] == 2
    for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                            (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=error):
            code, data = invoke()
            assert code == expected
            if isinstance(error, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "30"
    with patch.object(cli.nzfetch, "fetch_text", return_value="<html></html>"):
        assert invoke()[0] == 6


if __name__ == "__main__":
    check_listing()
    check_cli()
    print("[PASS] fixture listing, ACST boundaries, filters, schema and outage handling")
    raise SystemExit(run_contract_test(SKILL))
