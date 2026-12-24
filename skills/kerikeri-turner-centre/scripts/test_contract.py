#!/usr/bin/env python3
"""Offline regression checks for Turner Centre calendar."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, cli, fixture
from contract_test import audit_skill


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        assert code == expected, data
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == code and not data["results"]
        if page is None:
            fetch.assert_not_called()
        return data


def checks():
    fixture()
    check(None, 2, "--title", " ")
    check(None, 2, "--date", "2027-02-29")
    check(PAGE, 2, "--title", "missing")
    check(PAGE, 2, "--date", "2027-01-23")
    data = check(PAGE, 0, "--title", "sHoW")
    assert check(PAGE, 0, "--date", "2027-01-22")["results"] == data["results"][1:]
    for old, new in (("Fri 18", "Sat 18"), ("Dec 2026", "Dec 2025"), ("7:00 pm", "13:88"),
                     ("$24", "<del>$24</del>"), ("$24", "<s>$24</s>"), ("$24", "<strike>$24</strike>"),
                     ("$24", '<span style="text-decoration:line-through">$24</span>'), ("$24", "\ufffd24"),
                     ("Test Hall", ""), ("mec-time-details", "new"), ("$9", "$"),
                     ("2026-12-18", "2026-12-19"), ("www.iticket.co.nz", "invalid.example")):
        bad = PAGE.replace(old, new, 1)
        good = check(bad, 0)
        assert good["results"] == data["results"][1:]
        for doc in (good, check(bad, 2, "--title", "Example")):
            meta = doc["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["Card 1: Example Show"]
    for bad in ("", PAGE[:-15], PAGE.replace("</article>", "", 1), PAGE.replace("mec-event-title", "new"),
                PAGE + '<a rel="next">More</a>', PAGE + '<div class="mec-load-more-button">'):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert check(limited, 4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
