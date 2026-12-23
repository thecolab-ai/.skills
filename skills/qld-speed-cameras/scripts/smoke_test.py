#!/usr/bin/env python3
"""Exercise QLD Police site records and register counts."""
import io
import json
from datetime import datetime, timezone
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def sample(register="mobile"):
    return json.loads(SAMPLE.read_text(encoding="utf-8"))[register]


def invoke(data, code=0, args=(), register="mobile"):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=data), patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23, 11, tzinfo=timezone.utc)
        assert cli.main([register, "--json", *args]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.BASE + cli.DATASETS[register] and payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def exercise_fixtures():
    data = invoke(sample(), args=["--search", "COOKTOWN", "--limit", "1"])
    first, = data["results"]
    assert first["code"] == "128700001" and first["place"] == "Mulligan Hwy, Cooktown"
    assert data["meta"]["total_matches"] == 2 and data["meta"]["truncated"]
    assert data["meta"]["paging_complete"] and "stale" not in data["meta"]["scope"]
    data = invoke(sample(), args=["--label", "Parked"])
    assert data["results"][0]["site_type"] == "School"
    data = invoke(sample("trailer"), args=["--code", "tco187906"], register="trailer")
    row, = data["results"]
    assert row["place"] == "Anzac Ave, Kallangur" and row["label"] == "Parked" and row["site_type"] is None
    assert "stale" in data["meta"]["scope"]
    print("[PASS] fixture mobile numbers, trailer codes, labels, limit and stale warning")
    for args in (["--search", "unknown"], ["--code", "1234"], ["--label", "live"], ["--limit", "0"]):
        invoke(sample(), 2, args)
    for change in ({"data_processed": "2099-12-01T10:00:00Z"}, {"license": None}, {"records_count": 5}):
        bad = sample()
        bad[0]["metas"]["default"].update(change)
        invoke(bad, 6)
    for change in ({"site_number": 128700001}, {"site_status": "unknown"}, {"primary_descriptor": None}):
        bad = sample()
        bad[1][1].update(change)
        invoke(bad, 6)
    invoke([sample()[0], []], 6)
    invoke([sample()[0], sample()[1][:-1]], 6)
    print("[PASS] fixture unknown filters, invalid date, missing fields, duplicate and short export")
    invoke([cli.nzfetch.Blocked("blocked")], 4)
    invoke([cli.nzfetch.FetchError("unavailable")], 5)
    limited = invoke([sample()[0], cli.nzfetch.RateLimited("HTTP 429", retry_after="120")], 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocked, unavailable and rate limited")


def main():
    exercise_fixtures()
    for register in cli.DATASETS:
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main([register, "--limit", "1", "--json"])
        data = json.loads(out.getvalue())
        if code in (4, 5):
            print(f"[SKIP] live query exit code {code}: {data['error']['message']}")
            return 0
        assert code == 0, data
        row, = data["results"]
        m = data["meta"]
        assert row["code"] and m["total_matches"] == m["source_count"]
        print("[PASS] live", register, m["total_matches"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
