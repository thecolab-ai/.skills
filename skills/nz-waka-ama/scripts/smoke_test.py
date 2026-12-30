#!/usr/bin/env python3
"""Exercise the race calendar."""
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
    from datetime import date
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page, detail = sample["index"], sample["event"]
    args = ("--event", "2413")
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        assert run("--month", "2027-13")[0] == 2 and run(*args, "--search", "x")[0] == 2
        fetch.assert_not_called()
        assert run("--event", "999")[0] == 2 and run("--search", "missing")[0] == 2
        assert run("--month", "2027-01", "--search", "Karaapiro")[1]["results"][0]["event_id"] == "2413"
        assert cli.listings(page, date(2027, 1, 21))[0]["start_date_passed"]
        assert cli.listings(page.replace(">Sprints<", "><"), date(2027, 1, 1))[0]["distance_or_type"] is None
        for bad in ("", page[:-10], page + page, page.replace(">Jan<", ">Feb<"), page.replace(">16<", ">32<"),
                    page.replace("route", "other"), page + '<a rel="next">'):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = [page, detail]
        row, = run(*args)[1]["results"]
        assert row["start_date"] == "2027-01-16" and row["end_date"] == "2027-01-23"
        assert row["online_deadlines"]["Entries Close"] == "Sun, 22nd Nov 2026 at 11:59pm"
        assert row["online_deadlines"]["Roster Close"] == "Wed, 6th Jan 2027 at 11:59pm"
        fetch.side_effect = [page, detail.split("<ul")[0] + "</div>Postponed</html>"]
        row, = run(*args)[1]["results"]
        assert row["online_deadlines"] is None and row["change_warning"]
        for bad in (detail.replace("Karaapiro", "Other"), detail.replace("Sat 16th", "Fri 15th"),
                    detail.replace("Sun,", "Thu,"), detail.replace("Close:", "Ends:"), detail[:-10]):
            fetch.side_effect = [page, bad]
            assert run(*args)[0] == 6
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = [page, error]
            assert run(*args)[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, deadlines and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"])
        print("[PASS] live calendar", data["meta"]["listed"])
