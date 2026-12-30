#!/usr/bin/env python3
"""Test the Surfing NZ competition calendar."""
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
    with patch.object(cli, "fetch_text", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2026, 12, 24)
        dt.strptime = datetime.strptime
        assert run("--search", " ")[0] == 2
        assert run("--on", "2027-02-29")[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 4 and data["meta"]["latest_data"] == "2026-12-17"
        a, b, c, d = data["results"]
        assert a["listing"].endswith("Postponed") and a["start_date"] == "2026-12-12"
        assert run("--search", "raglan", "--on", "2027-04-04")[1]["results"] == [b]
        assert c["start_date"] == "2027-04-10" and d["end_date"] == "2027-08-07"
        assert run("--on", "2027-08-01")[1]["results"] == [d]
        assert run("--search", "Gisborne")[0] == 2
        assert run("--on", "2027-08-08")[0] == 2
        for bad in ("", sample[:-9], sample.replace("17 December 2026", "25 December 2026"),
                    sample.replace("July", "March"),
                    sample.replace("event permits", "permits"), sample + '<a rel="next">Next</a>'):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 8, 8)
        old = run()[1]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5
        return old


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
