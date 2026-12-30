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
    (bridge, hill), excluded = cli.parse(page, "north", now)
    assert excluded == 0 and bridge["inferred_sample"] == "2025-12-31T23:55+12:00"
    assert bridge["age_minutes"] == 10 and bridge["rainfall_mm"]["last_hour"] == 0
    assert list(bridge["rainfall_mm"].values()) == [0, 1.5, 2.5, 3, 4, 5, 6, 7, 29]
    assert hill["rainfall_mm"]["yesterday"] is None and hill["freshness"] == "stale"
    assert hill["rainfall_mm"]["seven_day_total"] == 7.5 and hill["unknown"] == ["yesterday"]
    rows, skipped = cli.parse(page.replace("Hill", "ESNZ"), "north", now)
    assert skipped == 1 and len(rows) == 1
    rows, _ = cli.parse(page.replace("31-Dec 23:55", "01-Jan 01:00"), "north", now)
    assert rows[0]["freshness"] == "future"
    north = ["--region", "north"]
    names = page.replace("Example Bridge", "Opihi").replace("Example Hill", "Arthur's Pass")
    with patch.object(cli, "fetch_text", return_value=names):
        for query, site in (("Ōpihi", "101"), ("Arthur’s Pass", "102")):
            assert cli.lookup(north + ["--site", query])["results"][0]["site_id"] == site
    with patch.object(cli, "fetch_text", return_value=page):
        data = cli.lookup(north + ["--site", "101"])
        assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["site"] == "Example Bridge"
        assert cli.lookup(north + ["--site", "bogus"])["error"]["code"] == 2
        assert cli.lookup(["--region", "west"])["error"]["code"] == 2
        assert cli.lookup(["--region", "south"])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=page.replace("1.5", "bad")):
        data = cli.lookup(north + ["--site", "101"])
        assert data["meta"]["partial"] and data["results"][0]["unknown"] == ["today"]
    with patch.object(cli, "fetch_text", return_value=page.replace("<td>0</td>", "")):
        assert cli.lookup(north)["meta"]["omitted"][0]["site"] == "Example Hill"
    for value in ("", "bad", "102"):
        with patch.object(cli, "fetch_text", return_value=page.replace("101", value)):
            data = cli.lookup(north + ["--site", "102"])
            if value == "102":
                assert data["error"]["code"] == 6
            else:
                assert data["meta"]["omitted"][0]["site"] == "Example Bridge"
                assert data["results"][0]["site_id"] == "102"
    for old, new in (("31-Dec 23:55", ""), ("31-Dec 23:55", "bogus"),
                     ("Bridge", "Bridge ESN\ufffd")):
        with patch.object(cli, "fetch_text", return_value=page.replace(old, new)):
            data = cli.lookup(north + ["--site", "102"])
            assert len(data["results"]) == 1 and data["results"][0]["site_id"] == "102"
            assert data["meta"]["partial"] and data["meta"]["omitted_count"] == 1
            assert data["meta"]["omitted"][0]["site"] == "Example Bridge".replace(old, new)
            assert cli.lookup(north + ["--site", "101"])["error"]["code"] == 6
            assert cli.lookup(north)["results"] == data["results"]
    for bad in ("", page[:-20], page.replace("mm</span>", "in</span>"), page.replace("102", "101"),
                page.replace("</table>", '</table><a rel="next" href="?page=2">Next</a>'),
                page.replace("31-Dec", "32-Dec"), page.replace("Example", "NIWA")):
        with patch.object(cli, "fetch_text", return_value=bad):
            data = cli.lookup(north)
            assert data["error"]["code"] == 6 and not data["results"]
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="23"), 4)):
        with patch.object(cli, "fetch_text", side_effect=[page, exc]):
            data = cli.lookup([])
            assert data["results"] == [] and data["error"]["code"] == code
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "23"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture region, year boundary, stale, blank, changed and blocked data")
    data = cli.lookup(["--region", "north", "--site", "Akaroa"])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        assert data["results"] and data["meta"]["latest_data"].endswith(" NZST")
        assert any(row["rainfall_mm"]["seven_day_total"] is not None for row in data["results"])
        assert all("Akaroa" in row["site"] for row in data["results"])
        print("[PASS] live Akaroa rain totals")
