#!/usr/bin/env python3
"""Offline source and repository checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixtures, invoke
from contract_test import audit_skill


def check_answers():
    pbs = (ROOT / "tests/fixtures/pbs.html").read_text(encoding="utf-8")

    def check(page, *args, expected=0):
        with patch.object(cli, "fetch_text", return_value=page):
            code, data = invoke(*args)
            assert code == expected, data
            return data

    meds = ("--scheme", "pbs")
    for scheme, source in (((), PAGE), (meds, pbs)):
        for bad in (source.replace("<html>", "<html><h1>Service is currently unavailable</h1>"),
                    source.replace("Page last updated: 1 January 2026.",
                                   "<del>Page last updated: 1 January 2026.</del>"),
                    source.replace('"dateModified": "2026-01-01T00:00:00+1100"',
                                   '<!--"dateModified": "2026-01-01T00:00:00+1100"-->')):
            check(bad, *scheme, expected=6)
    check(PAGE.replace("<p>The threshold", '<p ARIA-HIDDEN="true">The threshold'), expected=6)
    for amount in ('<span HIDDEN="hidden">$594.40</span>', '$5<style>td {display:none}</style>94.40'):
        data = check(PAGE.replace("$594.40", amount))
        assert data["meta"]["missing_groups"] == [cli.ORIGINAL]
    data = check(pbs.replace("$25.00", '<span STYLE="display:none">$25.00</span>'), *meds)
    assert data["meta"]["missing_groups"] == ["general patients"]
    notice = check(PAGE)["meta"]["notice"]
    assert "in full, before" in notice and "unverified payments" in notice and "1 January" in notice
    assert "Read more" not in notice
    notice = check(pbs, *meds)["meta"]["notice"]
    assert "usually resets" in notice and "1 January" in notice and cli.BRAND in notice
    for bad in (PAGE.replace("<p>Only", '<p hidden="hidden">Only'),
                PAGE.replace("<html>", "<html><h1>Service unavailable</h1>"),
                PAGE.replace("Verified payments are", "<del>Verified payments are</del>"),
                PAGE.replace("<p>The threshold", '<p aria-hidden="true">The threshold'),
                PAGE.replace("<p>Only", "<!--<p>Only").replace("</p><p>The", "</p>--><p>The")):
        check(bad, expected=6)
    check(pbs.replace("<html>", "<html><h1>Under maintenance</h1>"), *meds, expected=6)
    variants = PAGE.replace("’", "'").replace(")- General", ")– Gēneral").replace("out of pocket", "out-of-pocket")
    assert not check(variants)["meta"]["partial"]
    variants = pbs.replace("’", "'").replace("general patients", "gēneral—patients")
    assert not check(variants, *meds)["meta"]["partial"]
    for old, new in (("<td>$594.40", '<td colspan="2">$594.40'),
                     ("100%", "-100%"), ("$594.40", "\x00"),
                     ("$594.40", "<span hidden>$594.40</span>"), ("$594.40", "\ufffd")):
        bad = PAGE.replace(old, new)
        data = check(bad)
        assert len(data["results"]) == 2 and data["meta"]["skipped_count"] == 1
        assert cli.ORIGINAL in data["meta"]["skipped"][0]
    for amount in ("-$25.00", "<span hidden>$25.00</span>", "\ufffd"):
        data = check(pbs.replace("$25.00", amount), *meds)
        assert len(data["results"]) == 1 and data["meta"]["skipped_count"] == 1
        assert "general patients" in data["meta"]["skipped"][0] and "before" in data["meta"]["skipped"][0]
    with patch.object(cli, "fetch_text", return_value=PAGE.replace("$594.40", "N/A")), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
        assert "Skipped 1" in out.getvalue() and "in full, before" in out.getvalue()


if __name__ == "__main__":
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 27)
        check_answers()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_text", return_value=PAGE):
        clock.now.return_value = datetime(2027, 2, 1)
        code, data = invoke()
        assert not code and "2027 thresholds unknown" in data["meta"]["notice"] and data["results"]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        for target in (cli.PBS, cli.URL.split("?")[0]):
            fetch.return_value = (PAGE.encode(), "text/html", target)
            assert invoke()[0] == 6
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL.replace("?", "/?"))
        assert invoke()[0] == 0
        fetch.return_value = (b"", "text/html", cli.URL)
        assert invoke()[0] == 6
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
