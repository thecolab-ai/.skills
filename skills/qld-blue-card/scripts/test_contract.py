#!/usr/bin/env python3
"""Check Queensland renewal, no-fee and time qualifications against trimmed source pages."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = ROOT / "tests/fixtures"
    payment = (fixtures / "payment.html").read_text(encoding="utf-8")
    progress = (fixtures / "progress.html").read_text(encoding="utf-8")

    def run(*args, expected=0, source=None):
        if source is None:
            source = payment if args[0] == "fees" else progress
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]):
            result = cli.lookup(list(args))
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result.get("error", {}).get("code", 0) == expected, result
        if expected:
            assert not result["results"]
        return result

    full = run("fees")
    m = full["meta"]
    assert m["returned"] == m["total"] == 6 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == "2026-09-03" and m["effective_from"] == "2026-07-01"
    assert m["currency"] == "AUD" and "same" in m["renewal"]
    assert "linked" in m["no_application_fee_conditions"][0] and len(m["no_application_fee_conditions"]) == 4
    assert [r["fee"] for r in run("fees", "--item", "  Volunteer ")["results"]] == ["No fee", "$108.30"]
    assert run("fees", "--item", "DWS")["results"][0]["fee"] == "$15.00"
    assert run("fees", "--item", "replacement")["results"][0]["fee"] == "$16.35"

    times = run("times")
    assert times["meta"]["source_url"] == cli.PROGRESS and times["meta"]["latest_data"] == "2026-10-15"
    assert times["meta"]["returned"] == 5 and not times["meta"]["partial"]
    approval, delivery, delay, risk, combined = times["results"]
    assert "5 business days" in approval["statement"] and len(approval["conditions"]) == 2
    assert "21 days" in delivery["statement"] and "extra checks" in delay["statement"]
    assert "21 business days" in risk["statement"] and len(risk["conditions"]) == 2
    assert "first" in combined["conditions"][0] and "after" in combined["conditions"][1]

    for args in (["fees", "--item", " "], ["times", "--item", "X"], ["fees", "--item", "missing"]):
        run(*args, expected=2)
    for source in ("", payment[:-15], payment.replace("Fee</th>", "Value</th>"), payment + '<a rel="next">',
                   payment.replace("2026", "2099"), payment.replace("unpaid", "paid"),
                   payment.replace("are the same", "are different")):
        run("fees", source=source, expected=6)
    old = run("fees", source=payment.replace("2026", "2006"))
    assert any("Annual" in warning for warning in old["meta"]["notices"])
    for value in ("", "TBC", "�"):
        bad = payment.replace("$15.00", value)
        meta = run("fees", source=bad)["meta"]
        assert meta["partial"] and meta["returned"] == 5 and meta["skipped_count"] == 1
        assert "DWS" in meta["skipped"][0]["application"]
        run("fees", "--item", "DWS", source=bad, expected=6)
    for label, fragment in (("approval", "criminal history"), ("delivery", "21 days to arrive"),
                            ("combined", "first."), ("risk assessment", "21 business days")):
        meta = run("times", source=progress.replace(fragment, "unknown"))["meta"]
        assert meta["partial"] and meta["returned"] == 4 and meta["skipped"] == [{"stage": label}]
    run("fees", expected=4, source=cli.nzfetch.Blocked("403"))
    run("times", expected=5, source=cli.nzfetch.FetchError("timeout"))
    limit = run("fees", expected=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="90"))
    assert limit["error"]["retry_after"] == "90"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
