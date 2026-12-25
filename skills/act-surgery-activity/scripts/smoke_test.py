#!/usr/bin/env python3
"""Check one published month offline and the latest report live."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text  # noqa: E402


def offline(rows, *args, count=None):
    total = {"count": str(len(rows) if count is None else count), "max_updated_at": "2026-12-07T01:11:52.714Z"}
    if not rows and not count:
        del total["max_updated_at"]
    with patch.object(cli, "fetch", side_effect=[[total], rows]), patch.object(cli.time, "sleep"):
        return cli.lookup(args)


def check_fixtures():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/month.json").read_text())
    data = offline(rows, "--month", "2026-08", "--location", "north")
    assert data["meta"]["total"] == 18 and len(data["results"]) == 6
    urgent, = (r for r in data["results"] if r["clinical_urgency_category"] == "Urgent")
    assert urgent["location"] == "North Canberra Hospital"
    assert (urgent["monthly_outcome"], urgent["financial_year_to_date_outcome"]) == (247, 523)
    assert offline(rows)["meta"]["stale"]
    assert offline(rows, "--month", "2000-01")["error"]["code"] == 2
    assert offline(rows, "--location", "unknown")["error"]["code"] == 2
    assert offline(rows[:-1], count=18)["error"]["code"] == 6
    for args in ((), ("--month", "2026-08"), ("--location", "act")):
        none = offline([], *args)
        assert none["results"] == [] and "error" not in none and "are unknown" in none["meta"]["note"]
    assert offline([], count=18)["error"]["code"] == 6
    with patch.object(cli, "lookup", return_value=offline([])):
        assert_empty_text(cli.main, [], "are unknown")
    for bad in (rows[:-1], rows + rows[:1], rows[1:] + [dict(rows[0], monthly_outcome="")],
                [dict(r, financial_year="2025-26") for r in rows],
                [dict(r, time_period="Aug 2099", financial_year="2099-00") for r in rows],
                [{k: v for k, v in r.items() if k != "location"} for r in rows]):
        error = offline(bad)
        assert not error["results"] and error["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: counts, dates, filters, incomplete data and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert data["meta"]["paging_complete"] and len(data["results"]) == 18
    print("[PASS] live", data["meta"]["report_month"], data["meta"]["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
