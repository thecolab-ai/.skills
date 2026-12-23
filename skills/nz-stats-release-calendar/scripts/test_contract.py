#!/usr/bin/env python3
"""Offline tests for the Stats NZ upcoming export."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = (SKILL / "tests/fixtures/upcoming.ics").read_text(encoding="utf-8")


def query(*args, text=SAMPLE, today="2026-12-23"):
    now = datetime.fromisoformat(today).replace(tzinfo=cli.nztime.NZ)
    with patch.object(cli.nzfetch, "fetch_text", return_value=text), patch.object(cli.nztime, "now", return_value=now):
        return cli.read([*args, "--json"])


def fixtures():
    result = query("--title", "CONSUMERS price")
    assert result["meta"]["total_events"] == 4 and result["meta"]["matched"] == 3
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["paging_complete"]
    summer, autumn, _ = result["results"]
    assert summer["scheduled_at"] == "2027-01-27T10:45:00+13:00" and summer["zone"] == "NZDT"
    assert autumn["scheduled_at"] == "2027-04-23T10:45:00+12:00" and autumn["zone"] == "NZST"
    assert query("--month", "2027-04")["results"] == [autumn]
    assert query(today="2027-01-27T10:46")["results"][0] == autumn
    folded = SAMPLE.replace("Consumers", "Consu\r\n mers")
    assert query("--title", "Consumers", text=folded)["results"] == result["results"]


def hostile():
    for args in (("--month", "2026-13"), ("--title", ""), ("--title", "missing"), ("--month", "2028-07")):
        assert query(*args)["error"]["code"] == 2
    assert query(today="2029-01-01")["error"]["code"] == 6
    for bad in ("", "blocked", SAMPLE[:-15], SAMPLE.replace("SUMMARY:", "NAME:", 1),
                SAMPLE.replace("DTSTART;TZID=Pacific/Auckland", "DTSTART", 1),
                SAMPLE.replace("8444@", "8544@"), SAMPLE.replace("END:VEVENT", "", 1)):
        assert query(text=bad)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="90"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            result = cli.read(["--json"])
            assert result["error"]["code"] == code and result["results"] == []
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert result["error"]["retry_after"] == "90"


if __name__ == "__main__":
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
