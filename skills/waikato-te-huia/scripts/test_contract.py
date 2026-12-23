#!/usr/bin/env python3
"""Offline checks for Te Huia closures, fares and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIX = SKILL / "tests/fixtures"
C = (FIX / "closures.html").read_text(encoding="utf-8")
F = (FIX / "fares.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in cli.SOURCES.values()
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


@patch.object(cli, "PAIRS", {"NORTHBOUND from Hamilton to": ["Huntly"],
                           "SOUTHBOUND from Huntly to": ["Hamilton"]})
def check_fixture():
    code, data = invoke(C, "closures")
    assert code == 0 and data["meta"]["incomplete_dates"] == 1
    assert data["meta"]["site_alerts"] == ["Holiday Service reminder"]
    a, b = data["results"]
    assert a["start"] == "2099-01-01" and a["end"] == "2099-01-03"
    assert b["end"] is None and b["dates_as_printed"].endswith("Saturday 10 2099")
    for bad in ("", C[:-10], C.replace("Thursday", "Friday"), C.replace("2099", "2009"),
                C.replace("SECOND CLOSURE", "OTHER"), C.replace("h6", "h5"), C + '<a rel="next">Next</a>'):
        assert invoke(bad, "closures")[0] == 6
    code, data = invoke(F, "fares", "--destination", "Hamilton")
    assert code == 0 and data["meta"]["total"] == 2 and len(data["meta"]["conditions"]) == 3
    r, = data["results"]
    assert r["direction"] == "SOUTHBOUND" and r["bee_card"] == "$8.00" and r["paid_onboard"] == "$11.00"
    assert "$2.00" in data["meta"]["local_rule"]
    assert invoke(F, "fares", "--origin", "Missing")[0] == 2
    assert invoke(F, "fares", "--origin", "Hamilton", "--destination", "Hamilton")[0] == 2
    for bad in (F.replace("Huntly", "Missing", 1), F.replace("$8.00", "-"), F.replace("peak", "all"),
                F.replace("**With registered Bee Card", ""), F.replace("Rotokauri", "Other")):
        assert invoke(bad, "fares", "--origin", "Hamilton")[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"), "closures")[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), "fares")
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"), "closures")[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
