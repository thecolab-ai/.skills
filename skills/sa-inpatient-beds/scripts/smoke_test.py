#!/usr/bin/env python3
"""Check Adelaide hospital counts, alerts, dates and one live panel."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    now = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_json") as fetch:
        assert run("--hospital", "WCH")[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [sample, []]
        code, data = run("--hospital", "rah")
        assert not code and data["meta"]["latest_data"] == "2026-12-23T21:00:00+10:30"
        assert data["meta"]["total"] == 6 and data["meta"]["returned"] == 1
        assert data["results"] == [dict(code="RAH", hospital="Royal Adelaide Hospital", WFB=17, OCC=831, BASE=543)]
        damaged = [sample[0], dict(sample[1], BASE=None), *sample[2:]]
        for args, returned in [(("--hospital", "RAH"), 1), ((), 5)]:
            fetch.side_effect = [damaged, []]
            code, data = run(*args)
            assert not code and len(data["results"]) == returned, data.get("error")
            assert data["meta"]["partial"] and not data["meta"]["stale"]
            assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["code"] == "LMH"
            assert all(row["code"] != "LMH" for row in data["results"])
        fetch.side_effect = [damaged, []]
        assert run("--hospital", "LMH")[0] == 6
        fetch.side_effect = [[dict(r, WFB=None) for r in sample[:-1]] + sample[-1:], []]
        assert run()[0] == 6
        for bad in ([], sample[:-1], sample + sample, {"next": "page2"}, [sample[1], *sample[1:]],
                    [dict(sample[0], DTM1="23/12/2026 20:59"), *sample[1:]],
                    [dict(sample[0], HOSP_TYPE="COUNTRY"), *sample[1:]]):
            fetch.side_effect = [bad, []]
            assert run()[0] == 6
        for alert in ([{"messageText": "test"}], None, {}):
            fetch.side_effect = [sample, alert]
            assert run()[0] == 6
        for minutes in (117, 90, 91, 24 * 60):
            fetch.side_effect = [sample, []]
            now = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc) + timedelta(minutes=minutes)
            code, data = run()
            assert not code and len(data["results"]) == 6, (minutes, data.get("error"))
            assert data["meta"]["age_minutes"] == minutes
            assert data["meta"]["stale"] == data["meta"]["partial"] == (minutes > 90)
            assert ("current counts unknown" in data["meta"]["warning"]) == (minutes > 90)
        with redirect_stdout(io.StringIO()) as out:
            fetch.side_effect = [damaged, []]
            assert cli.main(["--hospital", "RAH"]) == 0
        assert "LMH" in out.getvalue() and "BASE" in out.getvalue()
        assert "Stale snapshot" in out.getvalue() and "current counts unknown" in out.getvalue()
        fetch.side_effect = [sample, []]
        now = datetime(2026, 12, 23, 10, 29, tzinfo=timezone.utc)
        assert run()[0] == 6
        for stamp, day, ok in [("05/04/2026 02:10", (4, 4), False), ("04/10/2026 02:10", (10, 3), False),
                               ("04/07/2026 02:10", (7, 3), True)]:
            now = datetime(2026, *day, 16, 50, tzinfo=timezone.utc)
            fetch.side_effect = [[dict(r, DTM1=stamp) for r in sample[:-1]] + sample[-1:], []]
            code, data = run()
            if ok:
                assert not code and data["meta"]["latest_data"].endswith("+09:30")
            else:
                assert code == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = [sample, cli.nzfetch.Blocked("HTTP 403")]
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture roster, counts, dates, DST, alert and error checks")
    code, data = run("--hospital", "FMC")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"][0]["code"] == "FMC" and data["meta"]["total"] == 6
    print("[PASS] live hospital", data["meta"]["latest_data"], "stale", data["meta"]["stale"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
