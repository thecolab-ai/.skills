#!/usr/bin/env python3
"""Exercise Olympic pool lane labels and closure overrides."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    lanes = (root / "lanes.html").read_text()
    hours = (root / "hours.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        assert run("--day", "Monday")[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [lanes, hours]
        code, data = run()
        assert code == 0 and data["meta"]["weekly_periods"] == 3
        assert [r["open_lanes"] for r in data["results"]] == [3, 4, 4]
        assert "Overlapping" in data["meta"]["warning"]
        holiday = data["meta"]["holiday_schedule"]
        assert holiday["season"] == "Summer 2026 – 27" and holiday["total"] == 3
        assert holiday["entries"][0]["notice"] == "Pool closed to the public"
        assert holiday["entries"][0]["facility_hours"] == "5:30am – 9pm"
        fetch.side_effect = [lanes.replace(cli.HOURS, "#")]
        assert run()[1]["meta"]["holiday_schedule"] is None
        for bad in ("", lanes[:-10], lanes.replace("open lanes", "lanes"), lanes.replace("3 reserved", "4 reserved"),
                    lanes.replace("Weekends", "Other"), lanes.replace("</body>", '<a rel="next"></a></body>')):
            fetch.side_effect = [bad]
            assert run()[0] == 6
        for bad in (hours[:-10], hours.replace("<td>", "<th>", 1), hours.replace("Summer", "Old")):
            fetch.side_effect = [lanes, bad]
            assert run()[0] == 6
        fetch.side_effect = [lanes, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture schedule, overlapping periods, holiday closures and failure modes")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["weekly_periods"] == len(data["results"]) > 0
        assert all(r["open_lanes"] + r["reserved_lanes"] == 6 for r in data["results"])
        print("[PASS] live recurring lane periods", data["meta"]["weekly_periods"])
