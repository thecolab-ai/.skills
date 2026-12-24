#!/usr/bin/env python3
"""Exercise the directory contract and make one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/nelson.json").read_text()


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_json", return_value=json.loads(SAMPLE)) as fetch:
        assert invoke("")[0] == 2 and not fetch.called
        assert invoke("Missing")[0] == 2
        code, data = invoke("Nelson")
        row, = data["results"]
        assert not code and data["meta"]["total"] == 1
        assert row["address"] == "59 Rutherford Street, Nelson"
        assert row["reception"] == "8:30 am - 8:30 pm"
        assert row["facilities"]["Shared facilities"] == ["Free WiFi"]
        for before, after in [('2026-', '2999-'), ('Reception:', 'New:'),
                              ('Shared facilities:', 'Moved:'), ('</li>', ''), ('yha-nelson/', 'yha-other/')]:
            fetch.return_value = json.loads(SAMPLE.replace(before, after))
            assert invoke()[0] == 6
        for key in ["X-WP-TotalPages", "X-WP-Total"]:
            fetch.return_value = json.loads(SAMPLE)
            fetch.return_value["headers"][key] = 2
            assert invoke()[0] == 6
        fetch.return_value = json.loads(SAMPLE.replace("2026-", "2012-"))
        assert invoke()[1]["meta"]["latest_data"].startswith("2012-")
        assert "unverified" in invoke()[1]["meta"]["notice"]
        fetch.return_value["body"] = []
        assert invoke()[0] == 6
        fetch.return_value["headers"].update({"X-WP-Total": 0, "X-WP-TotalPages": 0})
        from contract_test import assert_empty_text
        assert_empty_text(cli.main, [], "No hostel pages listed")
        for args in ((), ("Nelson",)):
            code, data = invoke(*args)
            assert code == 0 and data["results"] == [] and data["meta"]["total"] == 0
        fetch.return_value["error"] = "Service unavailable"
        assert invoke()[0] == 6
        del fetch.return_value["error"]
        fetch.return_value["status"] = 500
        assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke()
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: hours, facilities, paging, errors and dates")
    code, data = invoke("Taupō")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        row, = data["results"]
        assert row["town"] == "taupo" and row["reception"] and row["facilities"]
        print("[PASS] live Taupō hostel from", data["meta"]["total"], "listings")
