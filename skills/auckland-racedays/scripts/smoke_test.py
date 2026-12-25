#!/usr/bin/env python3
"""Exercise race day listings and advertised times."""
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
    folder = Path(__file__).resolve().parents[1] / "tests/fixtures"
    sample = (folder / "calendar.html").read_text()
    meeting = (folder / "meeting.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2026, 12, 26)
        dt.strptime = datetime.strptime
        for args in (("--venue", "unknown"), ("--date", "2026-12-25"), ("--date", "2027-02-29")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 2
        a, b = data["results"]
        assert a["venue"] == "Ellerslie Racecourse" and b["date"] == "2027-01-17"
        assert run("--venue", "PUKEKOHE")[1]["results"] == [b]
        assert run("--date", "2027-01-17", "--venue", "ellerslie")[0] == 2
        for bad in ("", sample[:-9], sample.replace("17 Jan 2027", "18 Jan 2027"),
                    sample.replace("__date", "__day"), sample.replace("/ellerslie/", "/other/"),
                    sample.replace("js-event-item", "other", 1), sample + '<a rel="next">Next</a>'):
            fetch.return_value = bad
            assert run()[0] == 6
        for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>',
                     '<a href="?page=2" aria-label="Next page">&gt;</a>'):
            fetch.return_value = sample + link
            assert run()[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 1, 18)
        assert run()[0] == 6
        dt.now.return_value.date.return_value = date(2027, 1, 17)
        assert run()[1]["results"] == [b]
        fetch.side_effect = [sample, meeting]
        code, data = run("--date", b["date"])
        assert code == 0 and data["meta"]["source_url"] == b["url"]
        assert data["results"] == [dict(b, opening="Grandstand opens at 12:00pm", first_race="First race starts at 1:00pm")]
        for bad in (meeting.replace("17 January", "16 January"), meeting.replace("Pukekohe Park", "Ellerslie"),
                    meeting.replace("1:00pm", "TBC"), meeting.replace("Grandstand opens", "Doors open")):
            fetch.side_effect = [sample, bad]
            assert run("--date", b["date"])[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, filters and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] >= len(data["results"]) > 0
        assert all(r["date"] >= data["meta"]["as_of"] for r in data["results"])
        print("[PASS] live calendar", data["meta"]["listed"])
