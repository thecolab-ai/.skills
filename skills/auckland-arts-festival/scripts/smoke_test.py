#!/usr/bin/env python3
"""Exercise programme filters, dates and errors."""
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
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/programme.html").read_text()
    with patch.object(cli, "fetch_text") as fetch:
        assert run("--search", " ")[0] == run("--access", "nope")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = sample
        code, data = run("--free", "--search", "whanau")
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["matches"] == 1
        day, = data["results"]
        assert day["free_label"] and day["start_date"] == day["end_date"] == "2027-03-07"
        coil, = run("--search", "Q Theatre")[1]["results"]
        assert not coil["free_label"] and coil["end_date"] == "2027-03-14"
        assert cli.parse(sample, None, cli.datetime(2027, 3, 15).date())[1]["range_ended"]
        assert run("--search", "unknown")[0] == run("--free", "--search", "coil")[0] == 2
        assert run("--access", "nzsl")[0] == 6
        check = '<input type="checkbox" name="accessibility[]" value="nzsl-interpreted-events" checked>'
        fetch.return_value = check + sample
        assert run("--access", "nzsl")[1]["meta"]["access_filter"] == "nzsl"
        assert run("--access", "audio-based")[0] == run()[0] == 6
        for bad in ("", sample[:-10], sample.replace("2027", "2028"), sample.replace("March", "invalid"),
                    sample.replace("venue", "address"), sample.replace("coil", "other", 1),
                    sample.replace("coil", "whaanau-day-2027"), sample + '<a rel="next">'):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture programme, duplicate views, filters and failures")
    for args in (("--free",), ("--access", "nzsl")):
        code, data = run(*args)
        if code in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        if code:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        assert data["meta"]["listed"] >= len(data["results"]) > 0
        if "--free" in args:
            assert all(s["free_label"] for s in data["results"])
        print("[PASS] live", args, len(data["results"]))
