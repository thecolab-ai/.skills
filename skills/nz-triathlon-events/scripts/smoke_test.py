#!/usr/bin/env python3
"""Test the calendar offline and with a live download."""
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
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/events.csv").read_bytes()
    with patch.object(cli.nzfetch, "fetch_text") as page, patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        page.return_value = f"SHEET_CSV_URL: '{cli.EXPORT}'"
        fetch.return_value = (sample, "text/csv", cli.EXPORT)
        assert run("--on", "2027-02-29")[0] == run("--search", " ")[0] == 2
        page.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 3 and data["meta"]["latest_data"] == "2027-02-14"
        a, b, c = data["results"]
        assert a["venue"] is None and cli.urlsplit(b["website"]).hostname == "mountfestival.kiwi"
        assert run("--on", "2027-02-14", "--search", "Taupō")[1]["results"] == [c]
        assert run("--on", "2027-02-15")[0] == run("--search", "unknown")[0] == 2
        for bad in (b"", sample.splitlines()[0], sample[:-9], sample.replace(b"start_date", b"day"),
                    sample.replace(b"14/02/2027", b"12/02/2027"), sample.replace(b"23/01", b"33/01"),
                    sample + b"Next page\n"):
            fetch.return_value = (bad, "text/csv", cli.EXPORT)
            assert run()[0] == 6
        fetch.return_value = (sample.replace(b"/2027", b"/2017").replace(b"/2026", b"/2016"),
                              "text/csv", cli.EXPORT)
        assert "Historical" in run()[1]["meta"]["warning"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        page.return_value = "SHEET_CSV_URL: 'other'"
        assert run()[0] == 6
        page.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        page.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar dates, filters, schema and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"]) > 0
        assert all(r["start_date"] <= r["end_date"] for r in data["results"])
        print("[PASS] live calendar", data["meta"]["listed"])
