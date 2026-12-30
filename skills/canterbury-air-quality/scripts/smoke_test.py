#!/usr/bin/env python3
"""Check daily readings, event totals and one live table."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/summary.html"


def fixtures():
    page = SAMPLE.read_text(encoding="utf-8")
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 1, 1, 1, tzinfo=cli.NZ)
        with patch.object(cli, "fetch_text", return_value=page):
            data = cli.lookup([])
            clock.now.assert_called_with(cli.NZ)
            assert data["meta"]["latest_data"] == "2025-12-31"
            assert data["meta"]["partial"] and data["meta"]["total"] == 2
            group, site = data["results"]
            assert group["kind"] == "airshed" and group["pm10_days_over_50"] == 0
            assert group["pm2_5_ug_m3"] == 8 and group["pm2_5_days_over_25"] == 7
            assert site["pm10_ug_m3"] == 12.5 and site["pm2_5_ug_m3"] is None
            assert site["unknown"] == ["pm2_5_ug_m3"] and site["url"].endswith("/123")
            assert cli.lookup(["--location", "EXAMPLE"])["results"] == [site]
            for args in (["--location", "bogus"], ["--location", " "], ["--page", "2"]):
                assert cli.lookup(args)["error"]["code"] == 2
        for old, new, key in (("12.5", "err", "pm10_ug_m3"), (">3</td>", ">367</td>", "pm2_5_days_over_25")):
            with patch.object(cli, "fetch_text", return_value=page.replace(old, new)):
                data = cli.lookup([])
                assert data["results"] and data["results"][0] == group
                assert data["meta"]["partial"] and data["results"][1][key] is None
                assert data["meta"]["invalid_readings"] == [{"location": site["location"], "field": key}]
        missing = page.replace("12.5", "ND").replace(">0</td>", "></td>").replace(">3</td>", ">?</td>")
        with patch.object(cli, "fetch_text", return_value=missing):
            assert cli.lookup(["--location", "Example"])["error"]["code"] == 6
        for bad in ("", page[:-20], page + page,
                    page.replace("2025", "2026"), page.replace("50μ", "51μ"),
                    page.replace(" - Example", ""),
                    page.replace('<td class="align-center">0</td>', "")):
            with patch.object(cli, "fetch_text", return_value=bad):
                data = cli.lookup([])
                assert data["error"]["code"] == 6 and not data["results"]
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        with patch.object(cli, "fetch_text", side_effect=exc):
            data = cli.lookup([])
            assert data["error"]["code"] == code and not data["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture thresholds, dates, locations, blank readings and errors")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        assert data["meta"]["total"] == len(data["results"])
        assert any(row["pm10_ug_m3"] is not None for row in data["results"])
        assert any(row["kind"] == "site" for row in data["results"])
        print("[PASS] live daily concentrations", data["meta"]["latest_data"])
