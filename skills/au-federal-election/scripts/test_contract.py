#!/usr/bin/env python3
"""Offline CLI checks with a trimmed AEC download."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def invoke(*args, expected=0, text=None, failure=None):
    output = io.StringIO()
    response = ((text or "").encode(), "text/csv", cli.SOURCE_URL)
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", return_value=response, side_effect=failure):
        code = cli.main(["results", *args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_results():
    smoke_test.check_fixture()
    text = smoke_test.SAMPLE.read_text(encoding="utf-8")
    invoke(text=text, expected=6)  # one division cannot represent Australia
    with patch.object(cli, "SEATS", {"ACT": 1}):
        for args in ([], ["--division", "bean"], ["--state", "act"]):
            data = invoke(*args, text=text)
            assert data["meta"]["matched_divisions"] == 1 and data["meta"]["complete"]
            assert data["results"][0]["candidates"][0]["tcp_votes"] == 51700
        invoke("--division", "Missing", text=text, expected=2)
        invoke("--state", "XX", expected=2)
        for invalid in ("", "<html>error</html>", text.replace("TotalVotes", "Total"),
                        text.replace("FinalResults", "Preliminary"), text.replace("2025-06", "2025-05"),
                        text.replace("51700", "51701"), text.replace(",Y,Y,", ",N,Y,"),
                        text.rsplit("\n", 2)[0], text + text.splitlines()[-1]):
            invoke(text=invalid, expected=6)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    invoke(failure=cli.nzfetch.Blocked("HTTP 403"), expected=4)
    limited = invoke(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_results()
        report["checks"].append("AEC final counts, filters, incomplete data and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
