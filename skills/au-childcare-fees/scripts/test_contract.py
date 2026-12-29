#!/usr/bin/env python3
"""Exercise report discovery, filters, source changes and network failures offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
from unittest.mock import patch

import cli
from smoke_test import INDEX, REPORT, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    canonical = REPORT.splitlines()[0]
    assert 'href="/early-childhood/' in canonical
    assert len(fixture(report=REPORT)["results"]) == 12
    for bad in (REPORT.replace('href="/', 'href="//example.org/', 1), canonical + REPORT):
        assert fixture(report=bad)["error"]["code"] == 6
    for extra in ("<title>503 Service Unavailable</title>", '<link REL = "next" href="?page=2">'):
        assert fixture(index=extra + INDEX)["error"]["code"] == 6
        assert fixture(report=extra + REPORT)["error"]["code"] == 6
    assert fixture("--state", "Western Australia")["results"] == fixture("--state", "WA")["results"]
    assert fixture("--care", "“Fāmily–day care”")["results"] == fixture("--care", "family")["results"]
    assert fixture("--care", "OSHC")["results"] == fixture("--care", "oshc")["results"]
    assert fixture("--care", " ’ ")["error"]["code"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(INDEX.encode(), "text/html", cli.INDEX + "?old")):
        assert cli.lookup([])["error"]["code"] == 6
    sentence = "The average hourly fee was $14.20, up 4.2% from September quarter 2025."
    summary = f"<h3>Fees</h3><p>{sentence}</p>"
    total, = fixture("--care", "total", report=summary + REPORT)["results"]
    assert total["annual_comparison"] == sentence
    with patch.object(cli, "lookup", return_value=fixture("--care", "total", report=summary + REPORT)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--care", "total"]) == 0
    assert sentence in out.getvalue()
    for bad in (summary.replace("14.20", "14.21"), summary.replace("2025", "2024"), summary * 2,
                f"<!--{summary}-->", f"<template>{summary}</template>", f"<script>{summary}</script>"):
        assert "annual_comparison" not in fixture("--care", "total", report=bad + REPORT)["results"][0]
    for args in (["--state", "NZ"], ["--care", ""], ["--state", "wa", "--care", "family"], ["--other"]):
        assert fixture(*args)["error"]["code"] == 2
    for index in ("", INDEX.replace("</html>", '<a rel="next"></a></html>'),
                  INDEX.replace("september-quarter", "other"), INDEX.replace("September", "New")):
        assert fixture(index=index)["error"]["code"] == 6
    assert "over 210" in fixture(now=datetime(2027, 5, 1))["meta"]["note"]
    for now in (datetime(2026, 9, 15), datetime(2026, 11, 1)):
        assert fixture(now=now)["error"]["code"] == 6
    for report in ("", REPORT[:-10], REPORT.replace("State or territory", "Care type"),
                   REPORT.replace("14.95", "15.10", 1), REPORT.replace("September", "December"),
                   REPORT.replace("Average hourly fee for Centre", "Average hourly fee for Family")):
        assert fixture(report=report)["error"]["code"] == 6
    for x in ("", "n.p.", "-13.85", "<del>13.85</del>", "13.850"):
        broken = REPORT.replace("13.85", x)
        data = fixture(report=broken)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert len(data["results"]) == 11 and data["meta"]["skipped"] == ["Tasmania row 6"]
        assert fixture("--state", "TAS", report=broken)["error"]["code"] == 6
    row = next(s for s in REPORT.splitlines() if "Tasmania" in s)
    assert fixture(report=REPORT.replace(row, ""))["meta"]["missing"] == ["Tasmania"]
    assert fixture(report=REPORT.replace(row, row * 2))["meta"]["skipped_count"] == 2
    assert fixture(report=REPORT.replace("13.85", "0"))["results"][-3]["average_hourly_fee_aud"] == "0.00"
    assert fixture(report=REPORT.replace("Family Day Care", "Other"))["meta"]["skipped"] == ["Care type row 2 (Other)"]
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.UnexpectedReply("bad data"), 6)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            data = cli.lookup(["--json"])
        assert data["error"]["code"] == code and data["results"] == []
        if exc.retry_after:
            assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    tests()
    print("[PASS] report dates, filters, partial fees and failures")
    raise SystemExit(run_contract_test(ROOT))
