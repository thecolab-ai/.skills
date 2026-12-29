#!/usr/bin/env python3
"""Check historical ACT walk-in centre activity offline and the latest month live."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli


def offline(a, b, *args, count=None):
    calls = []
    for rows in (a, b):
        total = {"count": str(len(rows) if count is None else count)}
        if rows:
            total["max_updated_at"] = rows[0][":updated_at"]
        calls.extend([[total], rows])
    with patch.object(cli, "fetch", side_effect=calls), patch.object(cli.time, "sleep"), \
            patch.object(cli, "LOCATIONS", ("ACT", "Weston Creek")), patch.object(cli, "datetime", wraps=datetime) as dt:
        dt.now.side_effect = lambda tz: datetime(2026, 12, 23, tzinfo=tz)
        return cli.lookup(args)


def check_fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/month.json").read_text())
    a, b = sample[cli.ACTIVITY], sample[cli.PERFORMANCE]
    data = offline(a, b, "--month", "2026-08", "--location", "weston creek")
    assert data["meta"]["stale"] and data["meta"]["total"] == 14 and not data["meta"]["partial"]
    assert len(data["results"]) == 7 and data["results"][0]["monthly_outcome"] == 2935
    gp, = (r for r in data["results"] if r["group"] == "GP referral")
    assert gp["monthly_outcome"] == 4.7 and gp["financial_year_to_date_outcome"] == 4.9
    for args in (("--month", "2027-01"), ("--month", "2026-13"), ("--location", "western"), ("--bad",)):
        assert offline(a, b, *args)["error"]["code"] == 2
    assert offline(a, b, count=15)["error"]["code"] == 6
    assert offline([], b)["meta"]["partial"]
    damaged = offline(a, [dict(r, time_period="May 2099") for r in b])
    assert len(damaged["results"]) == len(a) and "Performance unavailable" in damaged["meta"]["note"]
    for bad in (b[:-1], b + b[-1:], b[:-1] + [dict(b[-1], monthly_outcome="110")],
                b[:-1] + [dict(b[-1], unit_of_measure="Number")],
                b[:-1] + [dict(b[-1], financial_year="2025-26")],
                b[:-1] + [{k: v for k, v in b[-1].items() if k != "group_description"}]):
        changed = offline(a, bad)
        assert changed["meta"]["partial"] and len(changed["results"]) == 13
        assert changed["meta"]["missing"][0]["group"] == "Referred to ED"
    newer = offline([dict(r, time_period="Sep 2026") for r in a], b)
    assert newer["meta"]["report_month"] == "2026-09" and newer["meta"]["partial"]
    assert len(newer["results"]) == 2 and newer["meta"]["stale"]
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=exc):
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
    meta = data["meta"]
    if not meta["paging_complete"]:
        assert data["results"] and meta["partial"] and "unavailable" in meta["note"]
    elif meta["total"]:
        assert data["results"] and len(data["results"]) + len(meta["missing"]) == 42
    else:
        assert data["results"] == [] and "No activity" in meta["note"]
    print("[PASS] live", data["meta"]["report_month"], data["meta"]["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
