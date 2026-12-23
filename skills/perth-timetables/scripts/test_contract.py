#!/usr/bin/env python3
"""Offline GTFS contract and service-day edge cases."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, archive, fixtures

BOARD = ("departures", "99997")


def check(code, *argv, raw=None, failure=None):
    if raw is None:
        raw = archive(json.loads(SAMPLE.read_text()))
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_bytes", return_value=(raw, "application/zip", cli.URL), side_effect=failure
    ), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 22, 16, tzinfo=timezone.utc)
        flags = [] if any(arg.startswith("--format") for arg in argv) else ["--json"]
        assert cli.main([*argv, *flags]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    result = check(0, *BOARD)
    assert result["meta"]["service_date"] == "2026-12-23"
    assert result["results"][0]["trip_headsign"] == "Mends St Jetty"
    assert result["meta"]["stop"]["modes"] == "Ferry" and "free of charge" in result["meta"]["licence"]
    point = check(0, "stops", "Elizabeth Quay Jetty", "--bbox", "115,-32,116,-31", "--format", "geojson")
    assert point["features"][0]["geometry"]["coordinates"] == [115.856044444444, -31.9581827777778]
    for flags in [("--format", "json"), ("--format=json",)]:
        found = check(0, "stops", "Elizabeth Quay Jetty", *flags)
        assert found["results"][0]["stop_id"] == "99997"
        check(2, "stops", "absent", *flags)
    check(2, "stops", "absent")
    check(2, "departures", "99998")  # Last call with pickup_type=0
    check(2, *BOARD, "--date", "2026-12-25")
    check(2, *BOARD, "--date", "2027-07-14")
    sample = json.loads(SAMPLE.read_text())
    sample["stops"][0]["location_type"] = "1"
    check(2, *BOARD, raw=archive(sample))
    sample["stops"][0]["location_type"] = "0"
    sample["calendar_dates"].append(dict(service_id=sample["calendar"][0]["service_id"],
                                         date="20261226", exception_type="1"))
    sample["stop_times"][0].update(departure_time="24:05:00", timepoint="0")
    sample["stop_times"][2]["pickup_type"] = "1"
    result = check(0, *BOARD, "--date", "2026-12-26", raw=archive(sample))
    assert [r["departure_time"] for r in result["results"]] == ["24:05:00"]
    assert result["results"][0]["approximate"]
    check(6, *BOARD, raw=archive(sample)[:-20])
    sample["calendar"][0]["end_date"] = "20261222"
    check(6, *BOARD, raw=archive(sample))
    sample["calendar"][0]["end_date"] = "20270122"
    for stop in sample["stops"]:
        del stop[" stop_name"]
    check(6, *BOARD, raw=archive(sample))
    check(4, *BOARD, failure=cli.nzfetch.Blocked("blocked"))
    check(5, *BOARD, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, *BOARD, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
