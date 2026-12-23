#!/usr/bin/env python3
"""Offline daily WaterConnect checks."""
from contextlib import redirect_stdout
from datetime import timedelta
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import NOW, PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0, now=NOW):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke()
    assert data["meta"]["total_stations"] == 30 and data["meta"]["reported_in_results"] == 26
    assert data["meta"]["retrieved_at"].startswith("2026-12-23T01:45")
    assert invoke(now=NOW + timedelta(days=1))["meta"]["report_day"] == "previous day"
    assert invoke("--station", "LOCK 6")["meta"]["returned"] == 2
    assert invoke("--station", "Renmark")["results"][0]["level_m_ahd"] is None
    changed = json.loads(PAGE)
    changed.update(Cadell="0.00", Goolwa="-0.07")
    assert invoke("--station", "cadell", page=json.dumps(changed))["results"][0]["level_m_ahd"] == 0
    assert invoke("--station", "Goolwa", page=json.dumps(changed))["results"][0]["level_m_ahd"] == -0.07
    invoke("--station", "zzz", code=2)
    invoke("--station", " ", code=2)
    invoke(now=NOW + timedelta(days=2), code=6)
    invoke(now=NOW - timedelta(days=1), code=6)
    for bad in ("", "{}", PAGE[:-3], PAGE.replace("Lyrup", "Unknown"), PAGE.replace("Morgan", "Berri"),
                PAGE.replace("16.62", "N/A"), PAGE.replace("23/12", "31/13"), PAGE.replace("Lock 1 us", "Cadell"),
                json.dumps({k: v if k == "Date" else "" for k, v in changed.items()})):
        invoke(page=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
