#!/usr/bin/env python3
"""Offline register checks with synthetic entries."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
BODY = (SKILL / "tests/fixtures/register.html").read_text(encoding="utf-8")


def read(body=BODY, args=("--surname", "SAMPLE")):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[body]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        return cli.run([*args, "--json"])


def fixtures():
    out = read()
    first, other = out["results"]
    assert out["meta"]["total"] == 2 and out["meta"]["register_updated"] is None
    assert first["apc_expiry"] == "2027-03-31" and first["registration_date"] == "2022-03-10"
    assert first["scopes"] == [{"scope": "Psychologist", "conditions_listed": True},
                               {"scope": "Clinical Psychologist", "conditions_listed": False}]
    assert other["apc_start"] is None and other["apc_expiry"] is None
    assert "2025" not in str(other) and "Synthetic" not in str(first)
    assert read(args=["--number", "00-00002"])["results"] == [other]


def hostile():
    for args in ([], ["--number", "0"], ["--surname", " "], ["--number", "00-00009"],
                 ["--surname", "Sam"], ["--number", "00-00001", "--surname", "Sample"]):
        assert read(args=args)["error"]["code"] == 2
    for bad in ("", BODY[:-10], BODY.replace("</html>", "<a class='next' href='?p=2'>2</a></html>"), BODY.replace("00-00002", "00-00001"),
                BODY.replace("APC Valid", "APC"), BODY.replace("31/03/2027", "31/03/2026"),
                BODY.replace("10/03/2022", "10/03/2027"), BODY.replace("return 'N/A'", "return ''"),
                BODY.replace("Scope1Conditions", "Other"), BODY.replace("Scope1\": ", "Gone\": "),
                BODY.replace("Registered, but not practising", "Unknown"), BODY.replace("data: [", "data: [!")):
        result = read(bad)
        assert not result["results"] and result["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
