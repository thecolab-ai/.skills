#!/usr/bin/env python3
"""Offline CER summary and postcode CSV checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
HTML = (FIXTURES / "summary.html").read_text()
TRIMMED = HTML.replace("4,624,076", "29,107").replace("620,004", "4,681")
SOLAR = (FIXTURES / "solar.csv").read_text()
BATTERY = (FIXTURES / "battery.csv").read_text()


def run(*args, responses=None, today=date(2026, 12, 23), code=0):
    out = io.StringIO()
    with patch.object(cli, "today", return_value=today), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=responses or []) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["complete"] and data["meta"]["latest_data"] == "2026-11-30"
        assert data["meta"]["postcode_rows"] == 2 and len(data["results"]) == 1
        assert fetch.call_args_list[0].args[0] == cli.SOURCE_URL
        assert f"/sgu-{args[0]}-" in fetch.call_args.args[0]
    return data


def fixtures():
    assert cli.summary(HTML, "solar") == (date(2026, 11, 30), 4624076)
    assert cli.summary(HTML, "battery")[1] == 620004
    result = run("solar", "3029", "--month", "2026-10", responses=[TRIMMED, SOLAR])["results"][0]
    assert result["total_installations"] == 28952 and result["month_installations"] == 224
    result = run("battery", "0800", responses=[TRIMMED, BATTERY])["results"][0]
    assert result["postcode"] == "0800" and result["month_installations"] == 0
    assert result["total_installations"] == 3 and result["month"] == "2026-11"
    run("wind", "3029", code=2)
    run("solar", "800", code=2)
    run("solar", "0000", code=2)
    run("battery", "9999", responses=[TRIMMED, BATTERY], code=2)
    run("battery", "0800", "--month", "2025-06", responses=[TRIMMED, BATTERY], code=2)
    run("solar", "0800", responses=[TRIMMED], today=date(2027, 4, 1), code=5)
    run("solar", "0800", responses=[HTML, SOLAR], code=6)
    for bad in ("", SOLAR.replace("Nov 2026", "Oct 2026"), SOLAR.replace("3029", "0800"),
                SOLAR.replace("28,952", "28,951"), SOLAR.rsplit("\n", 2)[0]):
        run("solar", "0800", responses=[TRIMMED, bad], code=6)
    run("solar", "0800", responses=[cli.nzfetch.Blocked("403")], code=4)
    run("solar", "0800", responses=[cli.nzfetch.FetchError("network")], code=5)
    error = cli.nzfetch.RateLimited("429", retry_after="120")
    assert run("solar", "0800", responses=[TRIMMED, error], code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture CER reconciliation, months, postcodes, coverage and errors")
