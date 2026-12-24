#!/usr/bin/env python3
"""Offline prepay rate and CLI checks."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23)):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page,
                      side_effect=page if isinstance(page, Exception) else None):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-03-16" and meta["terms_from"] == "2024-05-20"
    assert meta["total"] == meta["returned"] == 19 and meta["paging_complete"]
    assert meta["gst_included"] and "Visitor SIM" in meta["conditions"][2]
    assert [r["rate"] for r in run("--service", "DATA")["results"]] == ["No charge", "$0.39 per MB"]
    assert run("--service", "018")["results"][0]["rate"] == "$2.30 per call"
    assert run("--service", "Satellite")["results"][1]["rate"] == "$1.60 per SMS"
    for term in ("", " ", "unlisted"):
        run("--service", term, code=2)
    run("--page", "2", code=2)
    run(today=date(2025, 1, 1), code=6)
    assert "unknown" in run(today=date(2028, 1, 1))["meta"]["warning"]
    for service in ("Calls to 0868", "SMS to 233", "Meet Me 083032", "Meet Me Collect 083033"):
        row, = [line for line in PAGE.splitlines() if service in line]
        run(page=PAGE.replace(row, ""), code=6)
    for bad in ("", PAGE[:-10], PAGE.replace("$0.39", ""), PAGE.replace("per MB", "per SMS"),
                PAGE.replace("incl.", "excl."), PAGE.replace("Visitor SIM", "Extra SIM"),
                PAGE.replace("16 March", "19 March"), PAGE.replace("Satellite calls", "Voice"),
                PAGE.replace("<td>Free</td>", ""), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
