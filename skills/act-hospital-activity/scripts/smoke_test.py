#!/usr/bin/env python3
"""Check historical ACT hospital activity offline and the latest month live."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text  # noqa: E402


def offline(a, b, *args, count=None):
    calls = []
    for rows in (a, b):
        calls.extend([[{"count": str(len(rows) if count is None else count),
                        "max_updated_at": rows[0][":updated_at"] if rows else None}], rows])
    with patch.object(cli, "fetch", side_effect=calls), patch.object(cli.time, "sleep"), \
            patch.object(cli, "datetime", wraps=datetime) as dt:
        dt.now.side_effect = lambda tz: datetime(2026, 12, 23, tzinfo=tz)
        return cli.lookup(args)


def check_fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/month.json").read_text())
    a, b = sample[cli.ACTIVITY], sample[cli.PERFORMANCE]
    data = offline(a, b, "--month", "2026-08", "--location", "ACT")
    assert data["meta"]["stale"] and data["meta"]["total"] == 14 and not data["meta"]["partial"]
    assert len(data["results"]) == 14 and data["results"][0]["monthly_outcome"] == 424
    admissions, = (r for r in data["results"] if r["measure"] == "Hospitalisations" and r["group"] == "All")
    assert admissions["monthly_outcome"] == 13177 and admissions["financial_year_to_date_outcome"] == 26741
    stay, = (r for r in data["results"] if r["measure"] == cli.STAY and r["group"] == "All")
    assert stay["monthly_outcome"] == 5.7 and stay["unit"] == "days"
    for value in ("<5", "0"):
        rows = [dict(r, monthly_outcome=value) if r["group_description"] == "Same-day" else r for r in a]
        record, = (r for r in offline(rows, b)["results"] if r["group"] == "Same-day")
        assert str(record["monthly_outcome"]) == value
    for args in (("--month", "2027-01"), ("--month", "2026-13"), ("--location", "western"), ("--bad",)):
        assert offline(a, b, *args)["error"]["code"] == 2
    assert offline(a, b, count=15)["error"]["code"] == 6
    none = offline([], [])
    with patch.object(cli, "lookup", return_value=none):
        assert_empty_text(cli.main, [], "figures are unknown")
    assert none["results"] == [] and "error" not in none and none["meta"]["latest_data"] is None
    assert "figures are unknown" in none["meta"]["note"]
    assert offline([], [], "--month", "2026-08")["results"] == []
    stays = offline([], b, "--location", "act")
    assert {r["measure"] for r in stays["results"]} == {cli.STAY} and stays["meta"]["partial"]
    assert cli.ACTIVITY in stays["meta"]["note"] and len(stays["meta"]["missing"]) == 10
    assert len(offline(a, [], "--location", "act")["results"]) == 10
    assert offline([], b, "--month", "2026-07")["error"]["code"] == 2
    assert offline([], b, count=1)["error"]["code"] == 6
    undated = a[:-1] + [dict(a[-1], time_period="?")]
    assert offline(undated, b, "--month", "2026-07")["error"]["code"] == 6
    assert offline(a, [dict(r, time_period="May 2099") for r in b])["error"]["code"] == 6
    for bad in (a[:-1], a + a[-1:], a[:-1] + [dict(a[-1], monthly_outcome="11,11")],
                a[:-1] + [dict(a[-1], unit_of_measure="Percentage")],
                a[:-1] + [dict(a[-1], financial_year="2025-26")],
                a[:-1] + [{k: v for k, v in a[-1].items() if k != "group_description"}]):
        changed = offline(bad, b, "--location", "act")
        assert changed["meta"]["partial"] and len(changed["results"]) == 13
        assert changed["meta"]["missing"][0]["measure"] == "Total patient days"
    conflict = dict(a[0], monthly_outcome="", financial_year_to_date_outcome="879")
    for rows in (a + [conflict], [conflict] + a):
        changed = offline(rows, b, "--location", "act")
        assert len(changed["results"]) == 13 and changed["meta"]["partial"]
        assert changed["meta"]["missing"] == [dict(location="ACT", measure="Babies born", group="All")]
        assert [x["measure"] for x in changed["meta"]["skipped"]] == ["Babies born", "Babies born"]
    newer = offline([dict(r, time_period="Sep 2026") for r in a], b, "--location", "act")
    assert newer["meta"]["report_month"] == "2026-09" and newer["meta"]["partial"]
    assert len(newer["results"]) == 10 and newer["meta"]["stale"]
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
    assert data["meta"]["paging_complete"] and len(data["results"]) == 54
    print("[PASS] live", data["meta"]["report_month"], data["meta"]["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
