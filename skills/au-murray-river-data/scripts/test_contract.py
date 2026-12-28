#!/usr/bin/env python3
"""Verify mixed site types, dates, number formats and partial coverage."""
from datetime import datetime
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture_checks():
    data = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    a, b, gates = data["rows"]
    page = data["start"] + a + b + gates + data["end"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch", return_value=page) as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T14:30:00+00:00")
        out = cli.run(["--json"])
        x, y, z = out["results"]
        assert out["meta"]["latest_data"] == "2026-12-23T14:00:00Z" and not out["meta"]["partial"]
        assert x["site"] == "Burtundy" and x["alert_flag"] and x["river"] == "Darling"
        assert x["readings"]["salinity"]["value"] == 775.3
        assert x["readings"]["salinity"]["updated_utc"] == "2026-12-22T22:00:00Z"
        assert x["readings"]["volume"]["value"] is None and x["readings"]["volume"]["recency"] == "not measured"
        assert y["readings"]["flow"]["value"] == 10228 and y["level_datum"] == "Australian Height Datum"
        assert z["gates"] == dict(open=0, total=593, updated_utc=None, recency="unknown")
        assert cli.run(["--search", "darling"])["results"] == [x]
        assert cli.run(["--search", "MURRAY"])["results"] == [y, z]
        assert cli.run(["--search", "Dārling–River"])["results"] == [x]
        assert cli.run(["--search", "River Murray"])["results"] == [y, z]
        fetch.return_value = page.replace("Burtundy", "Lock 1 downstream").replace("Hume Dam", "Lock 10")
        assert [r["site"] for r in cli.run(["--search", "lock 1"])["results"]] == ["Lock 1 downstream"]
        assert cli.run(["--search", "Lock 10"])["results"][0]["site"] == "Lock 10"
        fetch.return_value = page
        out = io.StringIO()
        with patch.object(cli.sys, "argv", ["cli.py"]), redirect_stdout(out):
            assert cli.main() == 0
        assert out.getvalue().count("FORECAST FLAG") == sum(r["forecast_flag"] for r in (x, y, z)) > 0
        for q in ("", "not present"):
            assert cli.run(["--search", q])["error"]["code"] == 2
        fetch.return_value = page.replace("0.83 m", "-0.29 m")
        assert cli.run([])["results"][0]["readings"]["water_level"]["value"] == -0.29
        for bad in ("10,228 L/d", "<del>10,228 ML/d</del>", "", "1,22 ML/d", "9" * 320 + " ML/d"):
            fetch.return_value = page.replace("10,228 ML/d", bad)
            d = cli.run([])
            assert d["meta"]["partial"] and d["meta"]["withheld"][0]["site"] == "Hume Dam"
            assert d["results"][1]["readings"]["flow"]["value"] is None
            assert d["results"][1]["readings"]["volume"]["value"] == 2403
        for old, new in (("T14:00:00Z", "T15:00:00Z"), ("24/12/2026 01:00", "24/12/2026 03:00")):
            fetch.return_value = page.replace(old, new, 1)
            assert cli.run([])["meta"]["partial"]
        fetch.return_value = page.replace("T14:00:00Z", "T15:00:00Z", 1).replace("01:00</time>", "02:00</time>", 1)
        assert cli.run([])["meta"]["withheld"][0]["reason"].startswith("future")
        for label, markup, site in (
            ("0 Gates", "<del>0 Gates</del>", "Lower Lakes Barrages"),
            ("593 Gates", "<s>593 Gates</s>", "Lower Lakes Barrages"),
            ("Burtundy", "<strike>Burtundy</strike>", "Burtundy"),
            ("Darling", '<span style="text-decoration:line-through">Darling</span>', "Burtundy"),
        ):
            fetch.return_value = page.replace(label, markup)
            result = cli.run([])
            assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1, label
            assert result["meta"]["skipped"][0]["site"] == site
            assert len(result["results"]) == 2 and all(r["site"] != site for r in result["results"])
        fetch.return_value = page.replace("0 Gates", "999 Gates")
        assert cli.run([])["meta"]["skipped"][0]["site"] == "Lower Lakes Barrages"
        assert cli.run(["--search", "Lower Lakes Barrages"])["error"]["code"] == 6
        fetch.return_value = page.replace('headers="view-field-discharge', 'headers="view-field-volume', 1)
        assert cli.run([])["meta"]["skipped_count"] == 1
        fetch.return_value = data["start"] + data["end"]
        assert cli.run([])["error"]["code"] == 6
        for bad in (page[:-10], page.replace("discharge", "changed"), "<link rel='next'>" + page,
                    '<a href="?page=2">2</a>' + page, '<link rel="alternate next" href="?start=50">' + page,
                    page.replace(b, "unavailable" + b),
                    page.replace(b, b[:-8]), data["start"] + "blocked" + data["end"], "challenge"):
            fetch.return_value = bad
            assert cli.run([])["error"]["code"] == 6
        fetch.return_value = page
        clock.now.return_value = datetime.fromisoformat("2026-12-26T12:30:00+00:00")
        readings = cli.run([])["results"][0]["readings"]
        assert readings["salinity"]["recency"] == "72h or older" and readings["temperature"]["recency"] == "over 24h"
        with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError()):
            assert cli.run([])["error"]["code"] == 3
        fetch.return_value = ""
        assert cli.run([])["error"]["code"] == 5
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    body = (sample["start"] + "".join(sample["rows"]) + sample["end"]).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.URL + "/")):
        assert len(cli.run([])["results"]) == 3
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.URL + "?page=2")):
        assert cli.run([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
