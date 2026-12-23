#!/usr/bin/env python3
"""Exercise supplier filters, dates, partial exports and failures offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, encoded, fixture
from contract_test import run_contract_test


def check_exports():
    result = fixture("certificates", "--name", "UNIVERSITY", "--limit", "1")
    assert result["meta"]["truncated"] and result["meta"]["matched"] == 2
    assert "over 30 days" in result["meta"]["warnings"][-1]
    result = fixture("certificates", "--abn", "12 377 614 012")
    assert result["results"][0]["EntityName"] == "MONASH UNIVERSITY"
    original = SAMPLE["certificates"][0]
    data = fixture("certificates", "--name", "Melbourne", rows=[dict(original, ABN="")])
    assert "lack an 11-digit ABN" in data["meta"]["warnings"][1]
    for args in [("certificates", "--name", "zzz"), ("certificates", "--abn", "1234"),
                 ("applications", "--certificate", "FJC-221013-255"), ("applications", "--name", " ")]:
        assert fixture(*args)["error"]["code"] == 2
    for rows in [[], [original, original], [dict(original, ExpiryDate="02/01/2025")],
                 [dict(original, IssueDate="31/02/2026")], [dict(original, IssueDate="01/03/2027")]]:
        assert fixture("certificates", "--name", "Uni", rows=rows)["error"]["code"] == 6
    blob = encoded("applications", SAMPLE["applications"])
    for bad in [blob.replace(b"TradeName", b"Label"), blob[:-6], b"<html>blocked</html>",
                blob.replace(b"17/09/2026", b"19/09/2026")]:
        assert fixture("applications", "--name", "University", blob=bad)["error"]["code"] == 6


def check_errors():
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=error), redirect_stdout(out):
            assert cli.main(["applications", "--name", "University", "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check_exports()
    check_errors()
    print("[PASS] register filters, dates, incomplete rows and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
