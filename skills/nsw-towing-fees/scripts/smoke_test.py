#!/usr/bin/env python3
"""Check published NSW Fair Trading columns and notes, offline and live."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    light, heavy = [(fixtures / (k + ".html")).read_text() for k in cli.PAGES]
    now = date(2026, 12, 23)
    rows, meta = cli.parse(light, "light", now)
    assert not meta["partial"] and "public holidays" in meta["business_hours"]
    assert rows[1]["charges"]["Maximum charge"] == "$7 per km"
    assert "20km" in rows[2]["item"] and rows[2]["charges"]["Maximum charge"] == "$6 per km"
    assert rows[-1]["charges"] == {"Maximum charge for each 24 hours or part of 24 hours": "$9"}
    rows, meta = cli.parse(heavy, "heavy", now)
    assert rows[1]["charges"][cli.FIRST + " – stolen vehicle"] == "$354"
    assert "dual rear axle" in rows[1]["notes"]
    assert rows[3]["charges"]["Maximum charge"] == "50%" and "labour costs only" in rows[3]["notes"]
    assert "awaiting repair" in rows[5]["notes"]
    assert list(rows[-1]["charges"].values()) == ["$58", "$0"]
    assert meta["latest_data"] == "2026-07-01" and meta["fee_period"] == "2026 to 2027"
    for broken in ("", heavy[:-18], heavy.replace("2026 to 2027", "2025 to 2026"),
                   heavy.replace("2026-07-01", "2099-07-01"), heavy.replace("exclude", "include"),
                   heavy.replace(" – stolen vehicle", ""), heavy.replace("<h2>Stand by rates</h2>", ""),
                   heavy.replace("<main>", '<main rel="next">'), heavy.replace("</table>", "", 1)):
        try:
            cli.parse(broken, "heavy", now)
        except ValueError:
            continue
        raise AssertionError("Changed or expired charges accepted")
    assert cli.lookup(["invalid"])["error"]["code"] == 2
    for value in ("", "354", "$354 per ton"):
        with patch.object(cli, "datetime") as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=heavy.replace("$354", value)):
            clock.now.return_value.date.return_value = now
            data = cli.lookup(["heavy"])
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["results"] == rows[:1] + rows[2:]
            failure = cli.lookup(["heavy", "--match", "missing"])
            assert failure["error"]["code"] == 2 and failure["meta"]["partial"]
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            failure = cli.lookup(["light"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: time and charge columns, damaged rows, dates and outages")
    for kind in cli.PAGES:
        data = cli.lookup([kind])
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP] live", data["error"]["message"])
                continue
            print("[FAIL] live", data["error"])
            return 1
        m = data["meta"]
        assert m["paging_complete"] and data["results"]
        print("[PASS] live", kind, m["fee_period"], m["returned"], "items", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
