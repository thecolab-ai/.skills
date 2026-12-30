#!/usr/bin/env python3
"""Offline fare filters, table shape, notice and network failures."""
import io
import re
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import FARES, CHANGE, fixtures


def check(code, *argv, fares=FARES, change=CHANGE):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[fares, change]), redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] in (cli.URL, cli.NEWS)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_redirects():
    url = cli.NEWS
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


if __name__ == "__main__":
    check_redirects()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, "pass", "--group", "concession")
    assert "all day on Christmas Day | from 6pm on New Year's Eve" in data["meta"]["notice"]["text"]
    assert data["meta"]["returned"] == 2 and data["meta"]["total"] == 8
    assert data["results"][1]["rates"]["Zone 2"] == "$1.08"
    assert "differ" in data["meta"]["warning"] and data["meta"]["notice"]["source_url"] == cli.NEWS
    assert check(0, "money")["results"][0]["rates"]["Weekend / daily cap"] == "N/A"
    money = check(0, "“Mȳki—Mōney”", "--group", "Fūll–fare")
    assert len(money["results"]) == 2
    assert money["meta"]["notice"]["daily_caps"] == {
        "weekday": {"full": "$11.60", "concession": "$5.80"},
        "weekend_and_public_holiday": {"full": "$8.40", "concession": "$4.20"}}
    check(6, "money", change=CHANGE.replace("$5.80 for concession", "$5.80 for full fare"))
    check(6, "money", change=CHANGE.replace("$4.20 for concession", "$4.20 for concessionary groups only"))
    shifted = FARES.replace(r'<td rowspan=\"4\">Free</td><td>$2.85</td>',
                            r'<td>$2.85</td><td rowspan=\"4\">Free</td>')
    assert shifted != FARES
    check(6, "money", fares=shifted)
    broken = FARES.replace("$5.70", "unknown")
    partial = check(0, "money", "--group", "full", fares=broken)
    assert partial["meta"]["skipped"] == 1 and partial["meta"]["total"] == 8
    assert "Full fare, daily" in partial["meta"]["warnings"][0]
    assert partial["results"] == money["results"][:1]
    assert partial["meta"]["notice"]["zone_1_2_and_caps_match_notice"] is None
    assert "unavailable" in partial["meta"]["warning"]
    missing = check(0, "pass", fares=FARES.replace("<td>$1.08</td>", ""))
    assert missing["meta"]["returned"] == 3 and "Concession" in missing["meta"]["warnings"][0]
    assert missing["meta"]["notice"]["zone_1_2_and_caps_match_notice"] is False
    failed = check(6, "money", "--group", "full", fares=broken.replace("$2.85", "", 1))
    assert failed["meta"]["source_url"] == cli.URL
    check(6, "money", change=CHANGE.replace("weekday daily cap", "other"))
    with patch.object(cli, "fetch_text", side_effect=[FARES.replace("$2.85", ""), CHANGE]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["pass"]) == 0
    assert "Skipped fare rows 2" in out.getvalue() and "Concession daily" in out.getvalue()
    check(2, "money", "--group", "child")
    check(2, "unknown")
    check(6, "money", fares=re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", FARES, count=1, flags=re.S))
    check(6, "money", fares=FARES.replace("<html>", "<html><link rel = 'next'>"))
    for old, new in (("Zone 2", "Zone 1"), ("rowspan", "colspan"), ("325 days", "x"),
                     ("Free</td>", "0</td>"), ("2026-12-16", "2026-11-40"),
                     ("<html>", '<a rel="next">Next</a>'), ("</html>", "")):
        assert old in FARES
        check(6, "pass", fares=FARES.replace(old, new))
    for page in ("", CHANGE[:-10], CHANGE.replace("$5.80", ""), CHANGE.replace("Youth myki", "")):
        check(6, "money", change=page)
    check(4, "pass", fares=cli.nzfetch.Blocked("403"))
    check(5, "money", change=cli.nzfetch.FetchError("timeout"))
    limited = check(4, "money", change=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
