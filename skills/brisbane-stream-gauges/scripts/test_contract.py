#!/usr/bin/env python3
"""Offline council telemetry contract."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, datetime, fixture_checks
from contract_test import audit_skill


def check(code, *args, data=SAMPLE, failure=None, now=NOW):
    out = io.StringIO()
    response = failure or [data["metadata"], data["observations"]]
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_json", side_effect=response):
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    meta = check(0)["meta"]
    assert meta["returned"] == 4 and meta["unknown"] == 1 and not meta["paging_complete"]
    geo = check(0, "--bbox", "152.8,-27.6,152.9,-27.5", "--format", "geojson")
    assert geo["features"][0]["geometry"]["coordinates"] == [152.864111, -27.587144]
    sample = deepcopy(SAMPLE)
    rows = sample["observations"]["results"]
    rows[0]["e1764"] = "-"
    row, = check(0, "--place", "moggill", data=sample)["results"]
    assert row["value"] == 0.43 and row["measured"] == "2026-12-23T20:45:00+10:00"
    for r in rows:
        r["e1764"] = "-"
    assert check(0, "--sensor", "e1764", data=sample)["results"][0]["value"] is None
    check(2, "--sensor", "bad")
    check(2, "--place", "  ")
    check(2, "--bbox", "1,2,3,4")
    check(6, now=NOW + timedelta(hours=1))
    check(6, now=NOW - timedelta(hours=1))
    raw = json.dumps(SAMPLE)
    for before, after in (('"total_count": 4', '"total_count": 104'), ('"mm"', '"m"'),
                          ('"e1588"', '"e1999"'), ('"E1588"', '"E1607"'), ('"0.48"', '"NaN"'),
                          ("10:50:00", "10:45:00"), ("sensor_id", "sensor"), ('"e2114": "0"', '"e2114": "-1"')):
        check(6, data=json.loads(raw.replace(before, after)))
    rows.pop()
    check(6, data=sample)
    sample["metadata"]["results"] = []
    check(6, data=sample)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
