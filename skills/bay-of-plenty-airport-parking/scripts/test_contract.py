#!/usr/bin/env python3
"""Offline checks for parking bands, cap conditions and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIX = SKILL / "tests/fixtures"
ROT = (FIX / "rotorua.html").read_text(encoding="utf-8")
TRG = (FIX / "tauranga.html").read_text(encoding="utf-8")
for last in (8, 10):
    names = [f"{i}-{i+1} hours" for i in range(1, 8)] + ["1 day"]
    names.extend(f"{i} days or part there of" for i in range(2, last + 1))
    TRG = TRG.replace("<!-- bands -->", "".join(f"<tr><td>{n}</td><td>$2</td></tr>" for n in names), 1)


def invoke(name, response):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[response]), redirect_stdout(out):
        code = cli.main([name, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke("tauranga", TRG)
    assert code == 0 and data["meta"]["latest_data"] == "2026-07-01"
    assert len(data["results"]) == 38 and data["results"][17]["fee"] == "$90.00"
    assert data["results"][-2]["fee"] == "$3.00" and len(data["meta"]["conditions"]) == 2
    code, data = invoke("rotorua", ROT)
    assert code == 0 and data["meta"]["fees_as_at"] is None and data["meta"]["source_url"] == cli.ROT
    assert len(data["results"]) == 11 and data["results"][0]["fee"] == "Free"
    assert len(data["meta"]["conditions"]) == 4 and data["results"][-1]["fee"] == "$50"
    for bad in ("", TRG[:-10], TRG.replace("2026", "2099"), TRG.replace("Short term fee", "Other"),
                TRG.replace("20", "15", 1), TRG.replace("$8", ""), TRG.replace("2-3 hours", "OTHER")):
        assert invoke("tauranga", bad)[0] == 6
    for bad in (ROT.replace("Free", "$1"), ROT.replace("$50", "$51", 1), ROT.replace("Cost", "Time"),
                ROT.replace("thereafter", ""), ROT + '<a rel="next">Next</a>'):
        assert invoke("rotorua", bad)[0] == 6
    assert invoke("unknown", "")[0] == 2
    assert invoke("rotorua", cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke("tauranga", cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke("rotorua", cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
