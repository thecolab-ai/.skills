#!/usr/bin/env python3
"""Exercise timetable filters and dates."""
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
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    data = sample["responseData"]
    first, second = data["cards"]

    class Clock(cli.datetime):
        @classmethod
        def now(cls, tz):
            assert tz == cli.NZ
            return cls(2026, 12, 24, 0, 3, tzinfo=tz)

    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_json") as fetch:
        for args in (("",), ("Example", "--date", "2027-01-02"), ("Example", "--date", "2026-02-29"),
                     ("Example", "--search", " ")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = sample
        code, result = run("example", "--search", "virtual")
        assert not code and result["meta"]["latest_data"] == "2026-12-31"
        row, = result["results"]
        assert row["start"] == "05:15" and row["duration_minutes"] == 30
        assert run("Example", "--date", "tomorrow")[1]["results"][0]["start"] == "17:00"
        assert run("Example", "--date", "2026-12-25")[1]["results"][0]["room"] == "Room B"
        assert run("unknown")[0] == run("Example", "--search", "nope")[0] == 2
        fetch.side_effect = [sample, dict(sample, responseData=dict(data, cards=[first, first, second]))]
        assert run("Example")[1]["results"][0]["source_cards"] == 2
        for dates in (data["weekdays"] + [{"date": "01 Jan 2027"}],
                      [{"date": "23 Dec 2026"}] + data["weekdays"][:-1]):
            fetch.side_effect = [sample, dict(sample, responseData=dict(data, weekdays=dates))]
            assert run("Example")[1]["results"] == [row]
        fetch.side_effect = [sample, dict(sample, responseData=dict(data, weekdays=data["weekdays"][:-1]))]
        assert run("Example", "--date", "2026-12-31")[0] == 6
        fetch.side_effect = [sample, dict(sample, responseData=dict(data, cards=[dict(first, siteName=None), {}]))]
        meta_result = run("Example")[1]
        assert meta_result["results"][0]["room"] is None and "Skipped" in meta_result["meta"]["warning"]
        for changes in (dict(weekdays=[]), dict(weekdays=data["weekdays"][::-1]),
                        dict(cards=None), dict(nextPage=2), dict(cards=[dict(first, status="Cancelled")]),
                        dict(cards=[dict(first, crmClubCode="02")]),
                        dict(cards=[dict(first, displayStartTime="5:15 PM")]), dict(cards=[dict(first, durationMins=0)])):
            fetch.side_effect = [sample, dict(sample, responseData=dict(data, **changes))]
            assert run("Example")[0] == 6
        fetch.side_effect = [dict(sample, success=False)]
        assert run("Example")[0] == 6
        fetch.side_effect = [sample, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, data = run("Example")
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("Example")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("Example")[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, duplicate cards, filters and failures")
    code, data = run("Hutt City")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["matches"] == len(data["results"]) > 0
        assert all(r["date"] == data["meta"]["date"] for r in data["results"])
        print("[PASS] live Hutt City", data["meta"]["matches"])
