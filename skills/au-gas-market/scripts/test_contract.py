#!/usr/bin/env python3
"""Offline INT651 and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/prices.csv").read_text()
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
        assert payload["meta"]["total"] == 21 and payload["meta"]["complete"]
    return payload


def fixtures():
    payload = run(0)
    assert payload["meta"]["reported_at"] == "2026-12-23T11:32:24+10:00"
    assert payload["meta"]["latest_data"] == "2026-12-24"
    assert len(payload["results"]) == 21 and payload["results"][-1]["gas_day"] == "2026-12-18"
    selected = run(0, "--hub", "syd", "--day", "2026-12-24")
    assert selected["meta"]["returned"] == 1 and selected["results"][0]["ex_ante_aud_per_gj"] == 11.5796
    assert selected["results"][0]["cap_applied"] is None
    capped = run(0, data=CSV.replace(",N,,,", ",Y,Y,12.00,", 1))
    assert capped["results"][0]["administered_price_cap_aud_per_gj"] == 12
    run(2, "--hub", "MEL")
    run(2, "--day", "2026-12-01")
    run(2, "--day", "2026-11-31")
    run(6, now=NOW + timedelta(days=2))
    run(6, now=NOW - timedelta(days=1))
    for bad in ("", CSV.rsplit("\n", 2)[0], CSV + CSV.splitlines()[-1], CSV.replace("hub_name", "name"),
                CSV.replace("BRI", "XYZ", 1), CSV.replace("12.0314", "nan"),
                CSV.replace(",N,,,", ",Y,Y,,", 1), CSV.replace("11:32:24", "10:00:00", 1)):
        run(6, "--hub", "ADL", data=bad)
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
    print("[PASS] fixture INT651 hub and gas day coverage, caps and errors")
