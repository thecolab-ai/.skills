#!/usr/bin/env python3
"""Check weekly XML scope, labels, dates, counts and transport failures."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    xml = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "week.xml").read_text()
    with patch.object(cli, "ROSTER", {"Statewide": (1, 2), "PHU": (1, 1)}), patch.object(
            cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        fetch.return_value = xml.encode("utf-16"), "text/xml", cli.URL
        result = cli.run(["example condition"])
        assert result["meta"]["latest_data"] == "2026-12-20"
        assert result["meta"]["area_total"] == 2 and result["meta"]["matches"] == 1
        row = result["results"][0]
        assert row["weeks"][1] == {"commencing": "2026-12-07", "notifications": 0}
        assert row["ytd_notifications"] == 73
        assert cli.run(["ABC", "--phu", "sample"])["results"][0]["ytd_notifications"] == 6
        assert len(cli.run([])["results"]) == 2
        for invalid in (["--phu", "unknown"], ["--hhs", "sample"], ["missing"], [""]):
            assert cli.run(invalid)["error"]["code"] == 2
        for bad in (xml.replace("TotalWeekCurrent", "Other"), xml.replace('"8"', '"-"'),
                    xml.replace("2026", "2024"), xml.replace("2026", "2028"),
                    xml.replace("12-14", "12-15", 1), xml[:-15],
                    xml.replace("Other example condition", "Example condition (ABC)¹"),
                    xml[:xml.rindex("<reporting.WeeklyReport")] + "</weeklyreportfile>"):
            fetch.return_value = bad.encode("utf-16"), "text/xml", cli.URL
            assert cli.run(["ABC"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["ABC"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.run(["ABC"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(["ABC"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    live = cli.run(["pertussis"])
    assert "error" not in live, live.get("error")
    assert len(live["results"]) == 1 and len(live["results"][0]["weeks"]) == 4
    print("PASS", live["meta"]["latest_data"], live["meta"]["area_total"], "statewide labels")
