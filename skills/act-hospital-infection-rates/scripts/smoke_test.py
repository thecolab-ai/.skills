#!/usr/bin/env python3
"""Check reporting months, zero values and missing data offline, then the live table."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def offline(rows, *args, count=None):
    total = {"count": str(len(rows) if count is None else count), "max_updated_at": "2026-12-07T01:09:41.554Z"}
    with patch.object(cli, "fetch", side_effect=[[total], rows]), patch.object(cli.time, "sleep"):
        return cli.lookup(args)


def check_fixtures():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    data = offline(rows, "infection")
    assert [r["monthly_outcome"] for r in data["results"]] == [0.8, 1.1, 0.2, 0.8]
    assert data["meta"]["latest_data"] == "2026-08" and data["meta"]["stale"]
    assert not data["meta"]["partial"] and "10,000" in data["results"][0]["rate_unit"]
    hygiene = offline(rows, "hygiene")
    assert hygiene["meta"]["latest_data"] == "2026-03" and hygiene["meta"]["stale"]
    assert hygiene["results"][0]["monthly_outcome"] == 82 and hygiene["results"][0]["rate_unit"] == "percent"
    zero = offline(rows, "infection", "--location", "university", "--month", "2025-10")
    assert zero["results"][0]["monthly_outcome"] == 0
    for args in [("other",), ("infection", "--location", "unknown"), ("hygiene", "--location", "north"),
                 ("hygiene", "--month", "2026-08"), ("infection", "--month", "2024-13")]:
        assert offline(rows, *args)["error"]["code"] == 2
    assert offline(rows, "infection", count=len(rows) + 1)["error"]["code"] == 6
    for bad in ([], rows * 50, [dict(r, financial_year="") for r in rows],
                [dict(r, time_period="Oct 2099") for r in rows],
                [{k: v for k, v in r.items() if k != "location"} for r in rows]):
        assert offline(bad, "infection")["error"]["code"] == 6
    act = next(r for r in rows if r["time_period"] == "Aug 2026" and r["location"] == "ACT")
    for damaged in (dict(act, monthly_outcome="-1"), dict(act, unit_of_measure="Percentage"), None):
        rest = [r for r in rows if r != act]
        subset = offline(rest + ([damaged] if damaged else []), "infection")
        assert subset["meta"]["partial"] and subset["meta"]["missing_locations"] == ["ACT"]
        assert len(subset["results"]) == 3
    dup = offline(rows + [dict(act, monthly_outcome="7")], "infection")
    assert dup["meta"]["skipped_count"] == 2 and len(dup["results"]) == 3
    bad_latest = [dict(r, monthly_outcome="101") if r["time_period"] == "Mar 2026" else r for r in rows]
    assert offline(bad_latest, "hygiene")["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup(["infection"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] periods, zero rate, gaps, changed units, duplicate and outage tests")
    data = cli.lookup(["infection"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and (data["results"] or meta["total"] == 0)
    print("[PASS] live", meta["total"], "source rows, skipped", meta["skipped_count"], meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
