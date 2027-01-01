#!/usr/bin/env python3
"""Exercise trimmed pay examples and the public New Cops page."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/pay.html").read_text()


def sample(*args, page=PAGE):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        return cli.lookup(args)


def fixtures():
    data = sample()
    trainee, first, fifth = data["results"]
    assert data["meta"]["latest_data"] == "2026-04-04T10:00:00+13:00"
    assert data["meta"]["pay_effective_date"] is None and not data["meta"]["partial"]
    assert trainee["training_weeks"] == 18 and trainee["annual_nzd"]["total_per_year"] == 55300
    assert "pct_payment" not in trainee["annual_nzd"]
    assert first["annual_nzd"]["salary"] == 60000 and not first["average"]
    assert first["additional_operational_shift_allowance_percent"] == 10
    assert fifth["average"] and fifth["annual_nzd"]["regular_income"] == 78400
    assert sample("--stage", "fifth-year")["results"] == [fifth]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture pay components, stage and page timestamp")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        assert all(r["annual_nzd"]["salary"] > 0 for r in data["results"])
        print("[PASS] live stages", meta["returned"], "skipped", meta["skipped"])
