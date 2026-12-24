#!/usr/bin/env python3
"""Test fee boundaries, repeated codes and dependent towage rows offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "fees.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, now=datetime(2026, 12, 24)):
    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run()
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == 7 and not meta["partial"]
    assert meta["approved_from"] == "2026-07-01" and meta["latest_data"] == "2027-06-30"
    assert not meta["outside_period"] and "Stationary Vehicle" in meta["scope"]
    for date in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
        assert run(now=date)["meta"]["outside_period"]
    assert run("--section", "parking")["results"][0]["amount_nzd"] == "1.23"
    assert [r["amount_nzd"] for r in run("--code", "p123")["results"]] == ["10.50", "18.00"]
    tow = run("--section", "towage")["results"]
    assert tow[0]["vehicle_weight"] == tow[1]["vehicle_weight"] == "Vehicle gross weight not exceeding 3000kgs"
    assert tow[2]["vehicle_weight"] == tow[3]["vehicle_weight"] == "Vehicle gross weight exceeding 3000kgs"
    for args in (("--code", ""), ("--code", "P1"), ("--code", "Q999"), ("--section", "unknown"),
                 ("--page", "2"), ("--section", "parking", "--code", "P123")):
        run(*args, expected=2)
    for page in ("", PAGE[:-9], PAGE + '<a rel="next">', PAGE.replace("incl GST", "ex GST"),
                 PAGE.replace("2027", "2025"), PAGE.replace("Towage Fees", "Extra")):
        run(page=page, expected=6)
    for old in ("$10.50", "P123 - Short stay", "<td>P123 - Short stay</td>"):
        d = run("--code", "P123", page=PAGE.replace(old, ""))
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["results"] == data["results"][2:3]
    broken = PAGE.replace("$85.45", "variable")
    d = run("--section", "towage", page=broken)
    assert d["meta"]["skipped_count"] == 2 and d["results"] == tow[:2]
    run("--section", "parking", page=PAGE.replace("$1.23", ""), expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
