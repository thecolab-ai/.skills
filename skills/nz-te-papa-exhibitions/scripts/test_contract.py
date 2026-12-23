#!/usr/bin/env python3
"""Offline exhibition card and visitor detail tests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
INDEX = (FIXTURES / "index.html").read_text(encoding="utf-8")
DETAIL = (FIXTURES / "detail.html").read_text(encoding="utf-8")


def invoke(code, *pages, command="show sample"):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages), redirect_stdout(io.StringIO()) as out:
        exit_code = cli.main(command.split() + ["--json"])
    data = json.loads(out.getvalue())
    assert code == exit_code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0, INDEX, command="list")
    assert data["meta"]["complete"] and data["meta"]["total"] == 1
    assert data["results"][0]["title"] == "Sample & Model"
    data = invoke(0, INDEX, DETAIL)
    row, = data["results"]
    assert row["notice"] == "Temporarily closed" and row["when"] == "Permanent exhibition"
    assert row.get("closure_note") == "Note: Closed for maintenance until late May.", row
    assert row["cost"] == "Example: $8\nOther: $9" and row["where"] == "Level 4"
    assert data["meta"]["latest_data"] == "2026-12-18T08:43:47+13:00"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, INDEX, command="show unknown")
    invoke(2, command="invalid")
    invoke(6, "")
    for old, new in (("2026-", "2099-"), ("</html>", ""), ("<article>", ""),
                     ('"callToAction":[]', '"callToAction":["more"]'), ("sample", "../outside")):
        invoke(6, INDEX.replace(old, new))
    for old, new in (("cost", "price"), ("Temporarily closed", "Open now"),
                     ("sample", "other"), ('"span"', '"block"')):
        invoke(6, INDEX, DETAIL.replace(old, new))
    invoke(4, cli.nzfetch.Blocked("blocked"))
    invoke(5, INDEX, cli.nzfetch.FetchError("unavailable"))
    data = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert data["error"]["retry_after"] == "30"
    print("[PASS] listings, visitor details, dates, disagreement, missing fields, network failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
