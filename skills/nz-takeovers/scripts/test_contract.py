#!/usr/bin/env python3
"""Offline tests for the Takeovers Panel register."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
DATA = json.loads((SKILL / "tests/fixtures/register.json").read_text(encoding="utf-8"))


def read(*args, payload=DATA):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[payload]):
        return cli.run([*args, "--json"])


def fixtures():
    whole = read()
    meta = whole["meta"]
    assert meta["total"] == meta["matched"] == 5 and not meta["partial"]
    assert meta["latest_data"] == "2026-09-04" and meta["retrieved_at"].endswith("Z")
    assert meta["source_url"] == cli.URL and meta["paging_complete"]
    assert whole["results"][3]["other_party"] is None
    scheme, offer = read("--query", "Bremworth")["results"]
    assert scheme["date"] is None and offer["date"] == "2026-09-04"
    dated = read("--query", "bremworth", "--year", "2026")
    assert dated["meta"]["undated_excluded"] == [scheme["url"]] and dated["results"] == [offer]
    assert read("--type", "takeover offer")["meta"]["matched"] == 2
    assert read("--type", "TAKEOVER OFFER (PARTIAL)")["results"] == [offer]
    assert read("--type", "partial")["results"] == [offer]
    assert read("--query", "Shift4", "--type", "Scheme of arrangement")["results"][0]["id"] == 1094
    assert read("--type", "full", "--year", "2026")["results"][0]["exemptions"] == "Yes"
    assert read("--type", "acquisition")["error"]["code"] == 2
    for change in ({"Link": "//example.invalid"}, {"Title": ""}, {"Date": "2025-02-29"}):
        bad = [dict(DATA["Transactions"][0], **change), *DATA["Transactions"][1:]]
        result = read(payload=dict(DATA, Transactions=bad))
        assert result["meta"]["partial"] and result["meta"]["matched"] == 4
        assert result["meta"]["skipped"][0]["id"] == 1094


def hostile():
    empty = read(payload=dict(DATA, Transactions=DATA["Transactions"][:0]))
    assert "error" not in empty and empty["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_json", return_value=dict(DATA, Transactions=[])):
        assert_empty_text(cli.main, [], "Current transaction status is unknown")
    partial = dict(DATA, Transactions=[dict(DATA["Transactions"][0], Title=""), *DATA["Transactions"][1:]])
    assert read("--query", "no such business", payload=partial)["error"]["code"] == 6
    for payload in ({}, None, dict(DATA, next="page2"),
                    dict(DATA, Transactions=[{"ID": 3}]), dict(DATA, TransactionTypes=[None])):
        assert read(payload=payload)["error"]["code"] == 6
    for args in (["--year", "202"], ["--year", "1900"], ["--type", "Buyout"],
                 ["--query", " "], ["--query", "no such business"]):
        assert read(*args)["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
        assert read(payload=exc)["error"]["code"] == code
    limited = read(payload=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["code"] == 4 and limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
