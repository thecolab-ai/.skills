#!/usr/bin/env python3
"""Check Australian childcare fee charts against trimmed source data and live."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
INDEX = (FIX / "index.html").read_text(encoding="utf-8")
REPORT = (FIX / "report.html").read_text(encoding="utf-8")


def fixture(*args, index=INDEX, report=REPORT, now=datetime(2026, 12, 23)):
    def reply(url, **kwargs):
        return (index if url == cli.INDEX else report).encode(), "text/html", url

    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        clock.now.return_value = now
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2026-09-30"
    assert data["meta"]["total"] == len(data["results"]) == 12
    assert data["meta"]["paging_complete"] and not data["meta"]["partial"]
    assert fixture("--state", "act")["results"][0]["average_hourly_fee_aud"] == "16.85"
    assert fixture("--care", "oshc")["results"][0]["average_hourly_fee_aud"] == "10.10"
    assert fixture("--state", "AUS", "--care", "total")["results"][0]["average_hourly_fee_aud"] == "14.20"
    assert fixture("--care", "centre")["meta"]["returned"] == 9


if __name__ == "__main__":
    check()
    print("[PASS] fixture totals, geography and care types")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(error["code"])
    else:
        assert data["meta"]["returned"] == len(data["results"]) > 0
        assert not data["meta"]["partial"], data["meta"]
        print("[PASS] live", data["meta"]["quarter"], len(data["results"]), "averages")
