#!/usr/bin/env python3
"""Test RAS public event listings."""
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
    from datetime import date, datetime
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    month = "2027-01"
    with patch.object(cli, "fetch", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2026, 12, 24)
        dt.strptime = datetime.strptime
        assert run("2027-13")[0] == 2 and run(month, "--search", " ")[0] == 2
        assert run(month, "--search", " ’ ")[0] == 2
        fetch.assert_not_called()
        code, data = run(month, "--search", "westport")
        assert code == 0 and data["meta"]["listed"] == 1 and data["meta"]["latest_data"] == "2026-05-19T02:06:51Z"
        row, = data["results"]
        assert row["categories"] == ["A&P Show", "Central"] and row["start_date"] == "2027-01-09"
        assert len(row["warnings"]) == 2 and run(month, "--search", "A&P")[1]["results"] == [row]
        assert run(month, "--search", "missing")[0] == 2
        assert run("2027-02")[0] == 6
        event, = sample["events"]
        withheld = dict(event, url=cli.SITE + "/event/example/", venue=dict(event["venue"], status="private"))
        fetch.return_value = dict(sample, events=[withheld, event], total=2)
        code, mixed = run(month)
        assert code == 0 and mixed["meta"]["listed"] == 2
        hidden, public = mixed["results"]
        assert all(hidden[k] is None for k in ("venue", "address", "city"))
        assert "Venue unknown" in hidden["warnings"][0] and public == row
        assert run(month, "--search", "Westport")[1]["results"] == [row]
        change = dict(event, venue=[], description="Postponed", timezone="UTC+12")
        fetch.return_value = dict(sample, events=[change])
        missing, = run(month)[1]["results"]
        assert missing["venue"] is None and any("cancellation" in w for w in missing["warnings"])
        fetch.return_value = dict(sample, events=[dict(event, title="&nbsp;")])
        assert run(month)[0] == 6
        for bad in ({}, dict(sample, events=[], total=0), dict(sample, total=2), dict(sample, total_pages=2),
                    dict(sample, next_rest_url="more"), dict(sample, events=[event, event], total=2)):
            fetch.return_value = bad
            assert run(month)[0] == 6
        for fields in ({"timezone": "UTC"}, {"start_date": "2027-01-08 08:00:00"}, {"status": "draft"},
                       {"end_date": "2026-12-30 17:00:00"}, {"modified_utc": "2027-01-10 12:00:00"}):
            fetch.return_value = dict(sample, events=[dict(event, **fields)])
            assert run(month)[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 1, 10)
        assert "passed" in run(month)[1]["results"][0]["warnings"][-1]
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            assert run(month)[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, filters and failures")
    code, data = run("2027-01")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"])
        print("[PASS] live calendar", data["meta"]["listed"])
