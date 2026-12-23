#!/usr/bin/env python3
"""Exercise the range download, nested GTFS and error envelopes offline."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, archive, fixtures

BOARD = ("departures", "10117")


def check(code, *argv, sample=None, failure=None, corrupt=False, short=False):
    inner = archive(sample if sample is not None else json.loads(SAMPLE.read_text()))
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as outer:
        outer.writestr("2/google_transit.zip", inner)
        outer.writestr("3/google_transit.zip", bytes(40000))
    raw = file.getvalue()
    if corrupt:
        raw = raw.replace(b"Jordanville", b"Xordanville", 1)
    result = dict(name="gtfs-schedule", resources=[dict(url=cli.URL, size=len(raw))])

    def fetch(url, **kw):
        assert url == cli.URL
        start, end = map(int, kw["headers"]["Range"].removeprefix("bytes=").split("-"))
        assert kw["max_bytes"] == end + 1 - start
        return raw[start:end + (0 if short else 1)], "application/zip", url

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_json", return_value=dict(success=True, result=result), side_effect=failure
    ), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), patch.object(
        cli, "CHUNK", 1000
    ), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 22, 13, tzinfo=timezone.utc)
        flags = [] if any(arg.startswith("--format") for arg in argv) else ["--json"]
        assert cli.main([*argv, "--mode", "metro", *flags]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, *BOARD)
    assert data["meta"]["service_date"] == "2026-12-23"
    assert data["meta"]["stop"]["platform"] == "1"
    assert data["results"][0]["trip_headsign"] == "Flinders Street"
    point = check(0, "stops", "Jordanville", "--bbox", "145,-38,146,-37", "--format", "geojson")
    assert point["features"][0]["geometry"]["coordinates"] == [145.11197651, -37.87360157]
    check(0, "stops", "10117", "--format=json")
    check(2, "stops", "absent", "--format", "json")
    check(2, "departures", "11214")
    check(2, *BOARD, "--date", "2027-07-14")
    sample = json.loads(SAMPLE.read_text())
    sample["calendar_dates"].append(dict(service_id=sample["calendar"][0]["service_id"],
                                         date="20261223", exception_type="2"))
    check(2, *BOARD, sample=sample)
    sample["calendar_dates"].pop()
    sample["stop_times"][0]["departure_time"] = "24:05:00"
    sample["stop_times"][2]["pickup_type"] = "1"
    data = check(0, *BOARD, sample=sample)
    assert [r["departure_time"] for r in data["results"]] == ["24:05:00"]
    check(6, *BOARD, corrupt=True)
    check(6, *BOARD, short=True)
    sample["calendar"][0]["end_date"] = "20261222"
    check(6, *BOARD, sample=sample)
    sample = json.loads(SAMPLE.read_text())
    for stop in sample["stops"]:
        del stop["stop_name"]
    check(6, *BOARD, sample=sample)
    check(4, *BOARD, failure=cli.nzfetch.Blocked("blocked"))
    check(5, *BOARD, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, *BOARD, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
