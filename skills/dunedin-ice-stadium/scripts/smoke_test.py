#!/usr/bin/env python3
"""Test public skating hours and price rows."""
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
    from datetime import datetime
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/panels.html").read_text()
    with patch.object(cli, "fetch_page", return_value=sample) as fetch, patch.object(cli, "datetime", wraps=datetime) as dt:
        dt.now.return_value = datetime(2026, 12, 24)
        assert run("--day", "missing")[0] == 2
        fetch.assert_not_called()
        code, data = run("--day", "friday")
        assert code == 0 and data["meta"]["listed"] == 16 and data["meta"]["returned"] == 4
        assert "reopen" in data["meta"]["notices"][0]
        assert [x["hours"] for x in data["results"]] == ["CLOSED", "CLOSED", "11:00am - 3:30pm", "CLOSED"]
        assert run("--day", "Friday Night Disco")[1]["results"] == data["results"][1::2]
        assert run("--day", "Monday")[1]["results"][1]["week"] == "4 Jan - 10 Jan"
        fees = run("--prices")[1]["results"]
        assert len(fees) == 9 and "accompanied" in fees[0]["admission"] and fees[0]["price"] == "$10"
        assert fees[4] == {"admission": "Gold Card & CS card", "price": "$12pp"}
        with redirect_stdout(io.StringIO()) as buf:
            assert cli.main(["--prices"]) == 0
            assert "9/9" in buf.getvalue() and "Family (2A + 2C) | $60" in buf.getvalue()
        for bad in ("", sample[:-9], sample.replace("Friday Night Disco", "Disco"),
                    sample.replace("<p>CLOSED</p>", "", 1),
                    sample.replace("4 Jan", "5 Jan"), sample + '<a rel="next">Next</a>'):
            fetch.return_value = bad
            assert run()[0] == 6
        for bad in (sample.replace("<p>$16</p>", ""), sample.replace("<p></p>", ""),
                    sample.replace("Prices", "Prices changed")):
            fetch.return_value = bad
            assert run("--prices")[0] == 6
        fetch.return_value = sample
        dt.now.return_value = datetime(2027, 2, 1)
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
    print("[PASS] fixture hours, prices and failures")
    try:
        page = cli.fetch_page(cli.URL)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
    else:
        with patch.object(cli, "fetch_page", return_value=page):
            for args in ([], ["--prices"]):
                code, data = run(*args)
                assert code == 0 and len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["listed"]
                print("[PASS] live", args or "hours", len(data["results"]))
