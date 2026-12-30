#!/usr/bin/env python3
"""Exercise the NZCF tournament calendar."""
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
    with patch.object(cli, "fetch_reply", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2026, 12, 24)
        dt.strptime = datetime.strptime
        assert run("--search", " ")[0] == run("--on", "2027-02-29")[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 3 and not data["meta"]["paging_complete"]
        a, b, c = data["results"]
        assert a["end_time"] == "03:00 PM" and a["start_date"] == "2027-01-22"
        assert b["end_date"] is b["start_time"] is None and b["venue"].startswith("15 Cathedral")
        assert c["start_time"] == "06:00 PM" and c["end_time"] is None
        assert run("--on", "2027-01-25", "--search", "CHRISTCHURCH")[1]["results"] == [a]
        assert run("--on", "2027-02-14")[1]["results"] == [b]
        assert run("--on", "2027-02-15")[0] == run("--search", "unknown")[0] == 2
        for bad in ("", sample[:-9], sample.replace("2027", "TBA"),
                    sample.replace("event-location-text", "venue"),
                    sample.replace("wpem-event-box-col", "new", 1), sample.replace('"false"', '"true"'),
                    sample.replace('data-per_page="20"', 'data-per_page="2"'), sample + '<a rel="next">'):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 2, 28)
        assert "have passed" in run()[1]["meta"]["warning"]
        for exc, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.RateLimited("429"), 4),
                          (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            assert run()[0] == code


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
        assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"]
        assert data["results"]
        print("[PASS] live calendar", data["meta"]["listed"])
