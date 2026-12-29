#!/usr/bin/env python3
"""Check price and section integrity offline."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture, main as smoke_main


def invoke(code, args=(), body=SAMPLE):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", side_effect=[body]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


@patch.object(cli, "today", return_value=date(2026, 12, 23))
def check(_):
    fixture()
    with patch.object(cli, "fetch_text", return_value=SAMPLE), redirect_stdout(io.StringIO()) as out:
        assert smoke_main() == 0
        assert "[PASS] live visible rows 3" in out.getvalue()
    data = invoke(0, ["--section", "x-ray", "--item", "a & b"])
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 1
    assert data["results"][0]["price_nzd"] == "$123"
    for args in (["--item", "  "], ["--section", "unknown"], ["--page", "2"],
                 ["--section", "Ultrasound", "--item", "C"]):
        invoke(2, args)
    for old, new in (("GST", "other"), ("</html>", ""), ("</body>", '<link rel="next">'),
                     ("ax-pg ", "renamed "), ("2026", "2027")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    assert "Stale" in invoke(0, body=SAMPLE.replace("2026", "2024", 1))["meta"]["notice"]
    invoke(6, body='<link rel="alternate next" href="/more">' + SAMPLE)
    invoke(6, body="")
    invoke(6, body=SAMPLE.replace("</body>", "<link REL = next></body>"))
    data = invoke(0, body=SAMPLE.replace("3 Clear", "5 Clear"))
    assert data["meta"]["partial"] and data["meta"]["advertised"] == 5
    invoke(6, ["--item", "missing"], SAMPLE.replace("3 Clear", "5 Clear"))
    for replacement in ("TBC", "", "<s>$123</s>"):
        data = invoke(0, body=SAMPLE.replace("$123", replacement))
        assert data["meta"]["partial"] and data["results"][0]["price_nzd"] is None
        assert data["results"][-1]["price_nzd"] == "$12.50"
    conflict = SAMPLE.replace(">C<", ">A &amp; B<")
    data = invoke(0, body=conflict)
    assert data["meta"]["partial"]
    assert data["meta"]["conflicting_rows"] == ["X-Ray row 1 (A & B)", "X-Ray row 2 (A & B)"]
    assert len(data["results"]) == 3
    reordered = SAMPLE.replace('<div class="e-div ax-pr ', '<div id="first" class="e-div ax-pr ', 1)
    assert invoke(0, body=reordered)["results"] == invoke(0)["results"]
    missing = SAMPLE.replace("ax-pr-n", "changed", 1)
    assert invoke(0, body=missing)["meta"]["skipped"] == ["X-Ray row 1"]
    invoke(6, ["--section", "X-Ray", "--item", "A & B"], missing)
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


@patch.object(cli, "today", return_value=date(2026, 12, 23))
def check_filters_and_conditions(_):
    body = SAMPLE.replace("Ultrasound", "CT Scans").replace(
        "<body>", "<body><p>Example, with children 1–15 receiving $20 off CT and ultrasound and other terms.</p>"
    ).replace("Indicative", "Indicative only. ProXtra vouchers accepted (for X-ray only) where issued.")
    for alias in ("CT", "ct scan", "CT Scans"):
        doc = invoke(0, ["--section", alias], body)
        assert [r["section"] for r in doc["results"]] == ["CT Scans"]
        assert "$20 off CT and ultrasound for children 1–15" in doc["meta"]["notice"]
        assert "ProXtra vouchers accepted (for X-ray only) where issued." in doc["meta"]["notice"]
        assert doc["results"][0]["price_nzd"] == "$12.50"
    assert len(invoke(0, ["--section", "Xray"])["results"]) == 2
    invoke(2, ["--section", "C"], body)
    assert "ProXtra" not in invoke(0)["meta"]["notice"]
    invoke(6, body=SAMPLE.replace("<body>", "<body><!--").replace("</body>", "--></body>"))
    invoke(6, body=SAMPLE.replace("ax-pr-n", "changed", 1).replace(
        "Prices in NZD", '<p class="ax-pr-n e-paragraph">Other</p>Prices in NZD'))
    conflict = SAMPLE.replace("A &amp; B", "Ā’s–B").replace(">C<", ">As-B<")
    assert len(invoke(0, body=conflict)["meta"]["conflicting_rows"]) == 2
    repeated = SAMPLE.replace("A &amp; B</p>", 'A &amp; B</p><p class="ax-pr-n e-paragraph">Other</p>', 1)
    data = invoke(0, body=repeated)
    assert data["meta"]["skipped"] == ["X-Ray row 1"] and data["meta"]["skipped_count"] == 1
    assert [r["price_nzd"] for r in data["results"]] == ["$0", "$12.50"]


@patch.object(cli, "today", return_value=date(2026, 12, 23))
def check_orphan_value(_):
    orphan = SAMPLE.replace("Prices in NZD", '<p class="ax-pr-v e-paragraph">$99</p>Prices in NZD')
    invoke(6, body=orphan)


@patch.object(cli, "today", return_value=date(2026, 12, 23))
def check_exact_section(_):
    # A damaged exact match must not silently switch to a different section.
    body = SAMPLE.replace("X-Ray", "CT Scans").replace("Ultrasound", "CT").replace("A &amp; B", "Other", 1)
    assert invoke(0, ["--section", "CT"], body)["results"][0]["price_nzd"] == "$12.50"
    broken = body.replace("A &amp; B", "")
    invoke(6, ["--section", "CT"], broken)


def check_interstitial():
    for message in ("<h1>Service unavailable</h1>", "<h1><span>Service</span> unavailable</h1>",
                    "<h1>Service unavailable", '<meta http-equiv="refresh" content="0">'):
        page = SAMPLE.replace("<html>", "<html>" + message)
        invoke(6, body=page)


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.URL + "maintenance")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_orphan_value()
    check_exact_section()
    check_filters_and_conditions()
    check_interstitial()
    check_redirects()
    import nztime
    assert cli.nztime.NZ.utcoffset(cli.datetime(2027, 1, 1)).total_seconds() == 13 * 3600
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
