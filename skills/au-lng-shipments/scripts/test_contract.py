#!/usr/bin/env python3
"""Offline LNG shipment and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/shipments.csv").read_text()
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
    assert payload["meta"]["latest_data"] == "2026-10-31"
    assert payload["meta"]["reported_sum_pj"] == "14.176"
    assert payload["meta"]["total"] == len(payload["results"]) == 5
    assert payload["results"][-2]["volume_pj"] == "0.000"
    assert run(0, "--facility", "qclng lng plant")["meta"]["reported_sum_pj"] == "7.120"
    older = run(0, "--month", "2026-09", "--facility", "544273")
    assert older["meta"]["returned"] == 1 and older["results"][0]["volume_pj"] == "3.791"
    assert older["meta"]["missing_plants_in_month"] == ["QCLNG LNG Plant", "GLNG (Curtis Island)"]
    run(6, "--month", "2026-09", "--facility", "544272")
    run(2, "--facility", "Unknown")
    run(2, "--month", "2026-12")
    run(2, "--month", "2026-13")
    run(6, now=NOW + timedelta(days=60))
    run(6, now=NOW - timedelta(days=60))
    for bad in ("", CSV + CSV.splitlines()[-1], CSV.replace("VolumePJ", "volume"),
                CSV.replace("544273", "101"), CSV.replace("3.791", "nan"), CSV[:-10]):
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
    print("[PASS] fixture LNG shipment dates, volumes and errors")
