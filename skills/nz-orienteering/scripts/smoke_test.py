#!/usr/bin/env python3
"""Test the calendar offline and with a live page."""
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
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli, "fetch_text", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        from datetime import date, datetime
        dt.now.return_value.date.return_value = date(2027, 1, 23)
        dt.strptime = datetime.strptime
        for args in (("--club", ""), ("--on", "2027-01-22"), ("--on", "2027-02-29"), ("--type", " ")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["latest_data"] == "2027-03-07"
        a, b = data["results"]
        assert a["location"] == "TBC" and b["types"] is None
        assert run("--on", "2027-01-24", "--type", "foot", "--club", "Taranaki")[1]["results"] == [a]
        assert run("--search", "riverhead")[1]["results"] == [b]
        for flag in ("--club", "--type", "--search"):
            assert run(flag, "missing")[0] == 2
        for bad in ("", sample[:-9], sample.replace("Club", "Host"),
                    sample.replace("alt=", "title=").replace("No Categories", "???"),
                    sample.replace("All Results", "50 Results"), sample + '<a rel="next">Next</a>',
                    sample.replace("<tr><td", "<tr hidden><td"), sample.replace("<tbody>", "<tbody></tbody>")):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 2, 1)
        assert run()[1]["results"] == [b]
        dt.now.return_value.date.return_value = date(2027, 3, 8)
        assert run()[0] == 2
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
        assert all(r["start_date"] <= r["end_date"] for r in data["results"])
        print("[PASS] live calendar", data["meta"]["listed"])
