#!/usr/bin/env python3
"""Exercise the NZDG event feed."""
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
    first, second = sample["events"]
    pending = dict(second, nzdgApproved=False, status="pending", id="sample-3", region="")

    def response(data):
        return json.dumps(data).encode(), "application/json", cli.API

    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response({"events": [first, pending, second]})) as fetch, \
            patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2027, 1, 31)
        assert run("--on", "2027-02-29")[0] == 2 and run("--search", " ")[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["source_rows"] == 3
        assert data["results"][0]["venue"] is None and data["results"][0]["sanction_rules_exempt"]
        assert data["results"][1]["pdga_url"] is None and data["results"][1]["format"] is None
        row, = run("--tour", "--on", "2027-02-01")[1]["results"]
        assert row["name"] == first["tournament_name"] and row["points_badge"] == first["pointsBadge"]
        assert run("--search", "Otago")[1]["results"] == [data["results"][1]]
        assert run("--on", "2027-02-02")[0] == 2 and run("--search", "missing")[0] == 2
        clock.now.return_value.date.return_value = date(2027, 2, 22)
        assert run()[0] == 0 and run("--on", "2027-01-30")[0] == 0
        clock.now.return_value.date.return_value = date(2027, 1, 31)
        fetch.return_value = response({"events": [pending]})
        code, data = run()
        assert code == 0 and data["results"] == []
        for bad in ({}, {"events": None}, dict(sample, next=2),
                    {"events": [first, first]}, {"events": [None]}, {"events": [dict(first, tour=0)]},
                    {"events": [dict(first, status="cancelled")]}, {"events": [dict(first, end_date="2027-01-01")]},
                    {"events": [dict(first, nzdgApproved="true")]}, {"events": [dict(first, pdgaEventUrl="other")]}):
            fetch.return_value = response(bad)
            assert run()[0] == 6
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            assert run()[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, approval, dates and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] >= len(data["results"]) and data["meta"]["source_rows"] > 0
        print("[PASS] live sanctioned events", len(data["results"]))
