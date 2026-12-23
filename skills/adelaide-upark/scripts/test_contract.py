#!/usr/bin/env python3
"""Offline spatial, timing, network and schema tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import MAP_SAMPLE, REPORT, check_fixture

SKILL = Path(__file__).resolve().parents[1]
NOW = datetime.fromisoformat("2026-12-23T10:43:00+00:00")


def invoke(*args, expected=0, parks=MAP_SAMPLE, error=None):
    with patch.dict(cli.REPORTS, {"52476": cli.REPORTS["52476"]}, clear=True), \
         patch.object(cli, "datetime", wraps=datetime) as clock, \
         patch.object(cli.nzfetch, "fetch_json", return_value=parks, side_effect=error), \
         patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (REPORT, "text/xml", url)), \
         redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == expected
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.MAP and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def checks():
    check_fixture()
    check = TestCase()
    data = invoke()
    assert data["meta"]["matched"] == 2 and data["meta"]["partial"]
    assert data["results"][0]["free_spaces"] == 491 and data["results"][1]["free_spaces"] is None
    geo = invoke("--bbox=138.59,-34.93,138.6,-34.91", "--format", "geojson")
    assert len(geo["features"]) == 1 and geo["features"][0]["geometry"]["coordinates"] == [138.6, -34.92]
    assert not geo["meta"]["partial"]
    invoke("--name", "no such park", expected=2)
    invoke("--bbox=138,-35,nan,-34", expected=2)
    for parks in ([], {}, MAP_SAMPLE * 2, MAP_SAMPLE[1:], [dict(MAP_SAMPLE[0], coords="nan,138.6")],
                  [dict(MAP_SAMPLE[0], url_title="other")]):
        invoke(expected=6, parks=parks)
    limited = invoke(expected=4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20"
    invoke(expected=4, error=cli.nzfetch.Blocked("HTTP 403"))
    invoke(expected=5, error=cli.nzfetch.FetchError("timeout"))
    local = NOW.astimezone(cli.ZoneInfo("Australia/Adelaide"))
    assert local.hour == 21 and local.replace(month=6).utcoffset().seconds == 34200
    for bad in (REPORT.replace(b"491", b"-1"), REPORT.replace(b"FreeSpaces", b"Total"),
                REPORT.replace(b"9:12", b"17:12"), REPORT.replace(b"Rundle", b"Another")):
        with check.assertRaises(ValueError):
            cli.read_report(bad, "Rundle Street", local)
    assert cli.read_report(REPORT, "Rundle Street", local.replace(hour=22))["free_spaces"] is None
    zero = REPORT.replace(b"491", b"0").replace(b"9:12:07", b"11:59:07")
    assert cli.read_report(zero, "Rundle Street", local.replace(hour=0, minute=2))["free_spaces"] == 0


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
