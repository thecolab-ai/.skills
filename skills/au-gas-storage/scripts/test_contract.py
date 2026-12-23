#!/usr/bin/env python3
"""Offline storage and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/stocks.csv").read_text()
NOW = datetime(2026, 12, 23, 16, tzinfo=cli.AEST)


def run(code, *args, data=CSV, now=NOW, error=None):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == cli.SOURCE_URL
    return payload


def fixtures():
    payload = run(0)
    assert payload["meta"]["latest_data"] == "2026-12-22"
    assert payload["meta"]["complete"] and payload["meta"]["total"] == len(payload["results"]) == 6
    assert payload["results"][0]["cushion_tj"] == 27.889
    assert run(0, "--facility", "iona ugs")["results"][0]["held_tj"] == 9341.737
    older = run(0, "--day", "2026-12-21", "--facility", "530042")
    assert older["meta"]["returned"] == 1 and older["results"][0]["held_tj"] == 9273.699
    partial = CSV.rsplit("\n", 2)[0]
    assert run(0, data=partial)["meta"]["missing_or_incomplete"] == ["SSSF"]
    run(6, "--facility", "SSSF", data=partial)
    assert not run(0, data=CSV.replace("9341.737", ""))["meta"]["complete"]
    run(6, "--facility", "Iona UGS", data=CSV.replace("9341.737", ""))
    run(2, "--facility", "Unknown")
    run(2, "--day", "2026-12-01")
    run(2, "--day", "2026-11-31")
    run(6, now=NOW + timedelta(days=1))
    run(6, now=NOW - timedelta(days=1))
    for bad in ("", CSV + CSV.splitlines()[-1], CSV.replace("HeldInStorage", "stock"),
                CSV.replace("530042", "101"), CSV.replace("9341.737", "nan"), CSV[:-10]):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture storage facility coverage, stocks and errors")
