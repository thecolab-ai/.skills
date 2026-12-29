#!/usr/bin/env python3
"""Check synthetic rows and one live regional table."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/region.html"


def fixtures():
    page = SAMPLE.read_text(encoding="utf-8")
    now = datetime(2026, 1, 1, 0, 5, tzinfo=cli.NZST)
    (bridge, lake), excluded = cli.parse(page, "north", now)
    assert excluded == 0 and bridge["inferred_sample"] == "2025-12-31T23:55+12:00"
    assert bridge["age_minutes"] == 10 and bridge["flow_m3_s"] == 0
    assert bridge["change_mm_h"] == -6 and bridge["peak_7d_stage_m"] == 1.23
    assert lake["flow_m3_s"] is None and lake["freshness"] == "stale"
    assert lake["water_temp_c"] is None and lake["peak_7d_flow_m3_s"] is None
    rows, skipped = cli.parse(page.replace("Stage Only", "ESNZ"), "north", now)
    assert skipped == 1 and len(rows) == 1
    rows, _ = cli.parse(page.replace("31-Dec 23:55", "01-Jan 01:00"), "north", now)
    assert rows[0]["freshness"] == "future"
    north = ["--region", "north"]
    with patch.object(cli, "fetch_region", return_value=page):
        data = cli.lookup(north + ["--site", "101"])
        assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["site"] == "Example Bridge"
        assert cli.lookup(north + ["--site", "bogus"])["error"]["code"] == 2
        assert cli.lookup(["--region", "west"])["error"]["code"] == 2
        assert cli.lookup(["--region", "south"])["error"]["code"] == 6
    with patch.object(cli, "fetch_region", return_value=page.replace("Example Bridge", "O'Shea Creek")):
        assert cli.lookup(north + ["--site", "Ō’Shea"])["results"][0]["site_id"] == "101"
    for old, new in (("31-Dec 23:55", ""), ("31-Dec 23:55", "bogus"), ("1.200", "bad")):
        with patch.object(cli, "fetch_region", return_value=page.replace(old, new)):
            data = cli.lookup(north + ["--site", "102"])
            assert len(data["results"]) == 1 and data["results"][0]["site_id"] == "102"
            assert data["meta"]["partial"] and data["meta"]["omitted_count"] == 1
            assert data["meta"]["omitted"][0]["site"] == "Example Bridge"
            assert cli.lookup(north + ["--site", "101"])["error"]["code"] == 6
            assert cli.lookup(north)["results"] == data["results"]
    for bad in ("", page[:-20], page.replace("mm/h", "cm/h"), page.replace("102", "101"),
                page.replace("<td>0</td>", ""),
                page.replace("31-Dec", "32-Dec"), page.replace("Example", "NIWA")):
        with patch.object(cli, "fetch_region", return_value=bad):
            data = cli.lookup(north)
            assert data["error"]["code"] == 6 and not data["results"]
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="23"), 4)):
        with patch.object(cli, "fetch_region", side_effect=[page, exc]):
            data = cli.lookup([])
            assert data["results"] == [] and data["error"]["code"] == code
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "23"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture region, year boundary, stale, blank, changed and blocked data")
    data = cli.lookup(["--region", "north", "--site", "Waimakariri"])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        assert data["results"] and data["meta"]["latest_data"].endswith(" NZST")
        assert any(row["stage_m"] is not None for row in data["results"])
        assert all("Waimakariri" in row["site"] for row in data["results"])
        print("[PASS] live Waimakariri stage observations")
