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

BOARD = ("departures", "6669")


def check(code, *argv, raw=None, failure=None):
    if raw is None:
        raw = archive(json.loads(SAMPLE.read_text()))
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_bytes", return_value=(raw, "application/zip", cli.URL), side_effect=failure
    ), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 22, 14, tzinfo=timezone.utc)
        flags = [] if any(arg.startswith("--format") for arg in argv) else ["--json"]
        assert cli.main([*argv, *flags]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    sample = json.loads(SAMPLE.read_text())
    sample["stops"][0]["stop_name"] = "St Paul's Park 'n' Ride"
    for query in ("St Pauls", "St Paul’s", "Park n Ride"):
        assert check(0, "stops", query, raw=archive(sample))["results"]
    sample["stops"][0]["stop_lat"] = ""
    meta = check(0, "stops", "Adelaide", raw=archive(sample))["meta"]
    assert meta["partial"] and meta["skipped_count"] == 1 and "6669" in meta["warning"]
    assert "6669" in check(6, *BOARD, raw=archive(sample))["error"]["message"]
    check(6, "stops", "St Pauls", raw=archive(sample))  # the unreadable stop has this name
    check(6, "stops", sample["stops"][0]["stop_code"], raw=archive(sample))
    check(2, "stops", "absent", raw=archive(sample))
    sample["stops"][1]["stop_name"] = ""
    check(6, "stops", "Adelaide", raw=archive(sample))
    sample = json.loads(SAMPLE.read_text())
    sample["stops"][1]["stop_lon"] = "nan"
    assert check(0, *BOARD, raw=archive(sample))["results"]
    sample["stops"][1]["stop_id"] = "6669"
    check(6, *BOARD, raw=archive(sample))
    check(2, "stops", "’")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert check(0, "departures", "6665")["results"] == []  # City terminus still carries pickup_type=0
    assert check(0, *BOARD)["meta"]["service_date"] == "2026-12-23"
    feature = check(0, "stops", "16494", "--bbox", "138,-35,139,-34", "--format", "geojson")["features"][0]
    assert feature["geometry"]["coordinates"] == [138.632404, -34.998108]
    for flags in [("--format", "json"), ("--format=json",)]:
        found = check(0, "stops", "16494", *flags)
        assert found["results"][0]["stop_id"] == "6669"
        check(2, "stops", "absent", *flags)
    check(2, "stops", "absent")
    check(2, "stops", "Belair", "--bbox", "NaN,-35,139,-34")
    check(2, "departures", "16494")
    check(2, *BOARD, "--date", "2027-07-14")
    empty = check(0, *BOARD, "--date", "2026-12-25")
    assert empty["results"] == [] and "No scheduled pickups listed" in empty["meta"]["warning"]
    sample = json.loads(SAMPLE.read_text())
    loop = dict(sample["stop_times"][0], stop_id="6665", stop_sequence="9")
    sample["stop_times"].append(loop)  # revisit the stop, out of file order
    earlier, = check(0, "departures", "6665", raw=archive(sample))["results"]
    assert earlier["departure_time"] == loop["departure_time"]
    blank = [dict.fromkeys(sample["stop_times"][0], "")]
    check(6, *BOARD, raw=archive(dict(sample, stop_times=blank)))  # a timetable with headings only
    sample["calendar_dates"].append(dict(service_id="holiday", date="20261225", exception_type="1"))
    for trip in sample["trips"][:2]:
        trip["service_id"] = "holiday"
    sample["stop_times"][0]["departure_time"] = "25:01:00"
    sample["stop_times"][1]["pickup_type"] = "1"
    result = check(0, *BOARD, "--date", "2026-12-25", raw=archive(sample))
    assert [r["departure_time"] for r in result["results"]] == ["25:01:00"]
    check(6, *BOARD, raw=archive(sample)[:-20])
    sample["feed_info"][0]["feed_end_date"] = "20261222"
    check(6, *BOARD, raw=archive(sample))
    for station in sample["stops"]:
        del station["stop_name"]
    sample["feed_info"][0]["feed_end_date"] = "20270409"
    check(6, "stops", "Belair", raw=archive(sample))
    check(4, *BOARD, failure=cli.nzfetch.Blocked("blocked"))
    check(5, *BOARD, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, *BOARD, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
