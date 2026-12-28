#!/usr/bin/env python3
"""Offline checks with trimmed GHCN-Daily records."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "tests/fixtures/weather.json").read_text())
NOW = datetime(2026, 12, 23, 11, 7, tzinfo=timezone.utc)


def invoke(code, *args, report=REPORT, failure=None):
    out = io.StringIO()
    with patch.object(cli, "fetch_json", return_value=report, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", "--station", "014015", "--month", "2025-01", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2025-01-31"
    assert data["meta"]["reporting_days"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["days_with_value"]["precipitation_mm"] == 2
    rows = data["results"]
    assert len(rows) == 31 and rows[-1]["precipitation_mm"]["value"] == 0
    assert rows[1]["precipitation_mm"]["reason"] == "no report"
    for flag, reason in (("T,,a", "trace"), ("H,,S", "uncertain precipitation"),
                         ("A,,S", "partial day precipitation"), (",X,a", "quality flag")):
        row = dict(REPORT[1], PRCP_ATTRIBUTES=flag)
        val = invoke(0, report=[row])["results"][-1]["precipitation_mm"]
        assert val["reason"] == reason and val["value"] is None
    for flag in ("B", "D", "F", "G"):
        rain = dict(REPORT[0], PRCP="10.2", PRCP_ATTRIBUTES=flag + ",,S")
        assert invoke(0, report=[rain])["results"][0]["precipitation_mm"]["value"] == 10.2, flag
    failed = dict(REPORT[0], PRCP_ATTRIBUTES="F,X,S")
    assert invoke(0, report=[failed])["results"][0]["precipitation_mm"]["reason"] == "quality flag"
    only_rain = {k: v for k, v in REPORT[0].items() if not k.startswith("T")}
    assert invoke(0, report=[only_rain])["results"][0]["maximum_c"]["reason"] == "missing"

    located = dict(REPORT[0], LATITUDE="-12.42", LONGITUDE="130.89", ELEVATION="30.4")
    data = invoke(0, "--station", "asn00014015", "--month", "2025–01", report=[located])
    meta = data["meta"]
    assert meta["month"] == "2025-01" and meta["station"] == "ASN00014015"
    assert "includeStationLocation=true" in meta["source_url"]
    assert meta["station_location"] == dict(latitude=-12.42, longitude=130.89, elevation_m=30.4)
    for value in ("NaN", "91", None, True):
        assert "station_location" not in invoke(0, report=[dict(located, LATITUDE=value)])["meta"]
    with patch.object(cli, "fetch_json", return_value=[located]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--station", "ASN00014015", "--month", "2025–01"]) == 0
    assert "latitude -12.42, longitude 130.89, elevation 30.4 m" in out.getvalue()
    moved = dict(located, DATE=REPORT[1]["DATE"], LONGITUDE="130.9")
    assert "station_location" not in invoke(0, report=[located, moved])["meta"]

    for bad in (dict(REPORT[1], TMAX="bad"), dict(REPORT[1], PRCP_ATTRIBUTES=None), {"DATE": "2025-01-31"}):
        data = invoke(0, report=[REPORT[0], bad])
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and "2025-01-31" in meta["skipped"][0]
        assert "Skipped 1" in meta["notice"] and meta["reporting_days"] == 1
        assert meta["latest_data"] == "2025-01-01" and meta["days_with_value"]["maximum_c"] == 1
        assert data["results"][0]["maximum_c"]["value"] == 32
        assert data["results"][-1]["maximum_c"]["reason"] == "skipped report"
    data = invoke(0, report=[None, *REPORT, REPORT[1]])
    assert data["meta"]["skipped_count"] == 3 and "row 1" in data["meta"]["skipped"][0]
    assert data["results"][-1]["precipitation_mm"]["reason"] == "skipped report"

    for bad in (dict(REPORT[1], NAME="DARW�N AIRPORT, AS"), dict(REPORT[1], NAME=", AS"),
                dict(REPORT[1], PRCP="1_2"), dict(REPORT[1], TMIN="2_0")):
        data = invoke(0, report=[REPORT[0], bad])
        assert data["meta"]["reporting_days"] == 1 and data["meta"]["skipped_count"] == 1
        assert data["results"][-1]["minimum_c"]["reason"] == "skipped report"
        invoke(6, report=[bad])
    assert "station_location" not in invoke(0, report=[dict(located, LATITUDE="-1_2")])["meta"]


def errors():
    invoke(2, "--station", "Sydney")
    invoke(2, "--month", "2025-13")
    invoke(2, "--month", "2027-01")
    invoke(2, "--page", "2")
    for broken in (None, {"next": 2}, REPORT + REPORT, [dict(REPORT[0], STATION="ASN00066037")],
                   [dict(REPORT[0], DATE="2024-01-01")], [dict(REPORT[0], PRCP="NaN")],
                   [dict(REPORT[0], PRCP=False)], [dict(REPORT[0], TMAX=True)],
                   [dict(REPORT[0], TMIN_ATTRIBUTES="")], [{"DATE": "2025-01-02"}]):
        invoke(6, report=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


def check_empty():
    raw = (ROOT / "tests/fixtures/empty.json").read_bytes()
    args = ["--station", "066037", "--month", "1800-01"]
    for change in (lambda url: cli.URL, lambda url: url.replace("066037", "066038"),
                   lambda url: url + "&stations=ASN00066037"):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (raw, "", change(url))):
            assert cli.lookup(args)["error"]["code"] == 6

    def redirect(url, **opts):
        path, query = url.split("?")
        return raw, "application/json", path + "/?" + "&".join(reversed(query.split("&"))).replace(",", "%2C")

    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=redirect), redirect_stdout(out):
            assert cli.main(args + flags) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No reports listed" in text


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
