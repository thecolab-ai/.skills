#!/usr/bin/env python3
"""Verify one public daily summary plus reordered and incomplete fixtures."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/table.html"


def fixtures():
    page = SAMPLE.read_text(encoding="utf-8")
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 1, 1, 1, tzinfo=cli.NZ)
        with patch.object(cli.nzfetch, "fetch_text", return_value=page):
            data = cli.lookup([])
            assert data["meta"]["latest_data"] == "2025-12-31"
            assert data["meta"]["stale_count"] == 2 and not data["meta"]["partial"]
            napier, hastings, awatoto = data["results"]
            assert napier["PM10"]["ug_m3"] == 4.5 and napier["PM2.5"]["ug_m3"] == 2
            assert napier["PM2.5"]["sample_date"] == "2025-12-30"
            assert hastings["PM10"]["ug_m3"] == 0 and hastings["PM10"]["freshness"] == "stale"
            assert awatoto["PM2.5"]["ug_m3"] == 0.8
            assert cli.lookup(["--site", "NAPIER"])["results"] == [napier]
            for args in (["--site", "bogus"], ["--site", " "], ["--page", "2"]):
                assert cli.lookup(args)["error"]["code"] == 2
        for bad in ("", page + '<a class="next" href="/more">2</a>', page[:-35], page + page, page[:-8], page + "<p>Unable to load data</p>", page.partition("<table><tr>")[0],
                    page[:page.rindex("</tr>") + 5], page.replace("PM2.5", "PM10"),
                    page.replace("Awatoto AQ", "St Johns"),
                    page.replace("&micro;", "m"), page.replace("2025", "2027")):
            with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
                data = cli.lookup([])
                assert data["error"]["code"] == 6 and not data["results"]
        for old, new in (("4.5", "ND"), ("31-12-2025", "01-01-2027"), ("31-12-2025", "")):
            with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace(old, new, 1)):
                data = cli.lookup([])
                assert data["meta"]["partial"] and data["results"][0]["PM10"]["ug_m3"] is None
                assert data["results"][0]["PM2.5"] == napier["PM2.5"]
        missing = "".join(line for line in page.splitlines() if "Awatoto AQ" not in line)
        with patch.object(cli.nzfetch, "fetch_text", return_value=missing):
            assert cli.lookup([])["meta"]["missing_sites"] == ["Awatoto AQ"]
            assert cli.lookup(["--site", "Awatoto"])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            data = cli.lookup([])
            assert data["error"]["code"] == code and not data["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture station joins, dates, units and failures")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        assert data["meta"]["total"] == len(data["results"])
        assert any(row["site"] in cli.SITES for row in data["results"])
        assert data["meta"]["latest_data"]
        print("[PASS] live daily monitoring stations", data["meta"]["latest_data"])
