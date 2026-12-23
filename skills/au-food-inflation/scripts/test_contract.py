#!/usr/bin/env python3
"""Offline ABS Table 3 coverage, periods, units and errors."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture, invoke, sample, workbook


def cases():
    raw = check_fixture()
    assert invoke(["--match", "zzz"], raw)["error"]["code"] == 2
    assert invoke(["--match", "MILK"], raw)["results"][0]["monthly_percent"] == -1.5
    assert invoke([], raw[:50])["error"]["code"] == 6
    for before, after in (("6/01/2027", "30/11/2026"), ("640103", "640102"),
                          ("October", "November"), ("</html>", "")):
        assert invoke([], raw, PAGE.replace(before, after))["error"]["code"] == 6
    for number, key, bad in [("2", "EE2", "Index Points"), ("3", "EE3", "Adjusted"),
                             ("8", "EE8", "46000"), ("120", "A120", "46000"),
                             ("120", "EE120", "NaN"), ("1", "EG1", "Changed")]:
        sheets = sample()
        assert key in sheets[0][number]
        sheets[0][number][key] = bad
        assert invoke([], workbook(sheets))["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        error = cli.lookup([])["error"]
        assert error["code"] == 4 and error["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.lookup([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup([])["error"]["code"] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("workbook_and_failure_cases")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
