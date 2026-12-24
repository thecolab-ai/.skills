#!/usr/bin/env python3
"""Test Clubs New Zealand calendars and filters."""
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
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2027, 2, 7)
        dt.strptime = datetime.strptime
        for args in ((), ("--club", " "), ("--on", "2027-02-29"), ("--on", "2027-02-06")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        code, data = run("--sport", "Golf", "--on", "2027-02-07")
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["start_date"] == "2027-02-06" and data["meta"]["latest_data"] == "2027-02-07"
        row, = run("--club", "gore", "--sport", "multi sport")[1]["results"]
        assert row["start_date"] == row["end_date"] == "2027-04-18"
        for flag in ("--sport", "--club"):
            assert run(flag, "missing")[0] == 2
        for bad in ("", sample[:-9], sample.replace("tournament-item-date", "date", 1),
                    sample.replace("6 - 7", "6 - 8", 1), sample.replace("6 - 7", "9 - 7"),
                    sample.replace("Citizens Club", "Other", 1), sample + '<a rel="next">Next</a>',
                    sample.replace("tournament-month-item", "tournament-sport-item", 1)):
            fetch.return_value = bad
            assert run("--sport", "golf")[0] == 6
        for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>',
                     '<a href="?page=2" aria-label="Next page">&gt;</a>'):
            fetch.return_value = sample + link
            assert run("--sport", "golf")[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 4, 19)
        assert run("--sport", "golf")[0] == 6
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            assert run("--sport", "golf")[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, filters and failures")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, allowed_hosts=["www.clubsnz.org.nz"], timeout=14, max_bytes=850000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
    else:
        today = cli.datetime.now(cli.NZ).date().isoformat()
        items = cli.parse(page)
        candidate = next(r for r in items if r["end_date"] >= today)
        with patch.object(cli.nzfetch, "fetch_text", return_value=page):
            code, data = run("--sport", candidate["sport"])
            assert code == 0 and candidate in data["results"]
        print("[PASS] live calendar", len(items))
