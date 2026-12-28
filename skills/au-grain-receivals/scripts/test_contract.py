#!/usr/bin/env python3
"""Check the report date, scope, tonnages and failure modes offline."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
INDEX, PAGE = SAMPLE["index"], SAMPLE["report"]


def run(index=INDEX, page=PAGE, day=datetime(2026, 12, 23)):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch", side_effect=[index, page]):
        clock.now.return_value = day
        return cli.lookup(["--json"])


def checks():
    doc = run()
    assert doc["meta"]["latest_data"] == "2026-12-17" and doc["meta"]["season"] == "2026-27"
    assert doc["meta"]["paging_complete"] and not doc["meta"]["partial"]
    assert doc["results"][0]["since_last_report_tonnes"] == 0
    assert doc["results"][1]["season_total_tonnes"] == 1100
    assert not doc["meta"]["stale"] and run(day=datetime(2027, 1, 1))["meta"]["stale"]
    assert run(day=datetime(2026, 12, 16))["error"]["code"] == 6
    assert cli.lookup(["--state", "other"])["error"]["code"] == 2
    for bad in ["", INDEX[:-8], INDEX.replace("2026-27", "2025-26"), INDEX.replace("-17-", "-18-")]:
        assert run(index=bad)["error"]["code"] == 6
    first = "<tr><td>Queensland</td><td>0</td><td>900</td></tr>"
    partial = run(page=PAGE.replace(first, "<!--" + first + "-->"))
    assert partial["meta"]["partial"] and len(partial["results"]) == 3
    assert partial["meta"]["missing_regions"] == ["Queensland"]
    for attr in ["hidden", 'style="display:none"', 'style="visibility: hidden"']:
        partial = run(page=PAGE.replace("<tr><td>Queensland", f"<tr {attr}><td>Queensland"))
        assert partial["meta"]["partial"] and len(partial["results"]) == 3
        assert partial["meta"]["skipped"][0]["region"] == "Queensland"
        assert run(page=PAGE.replace("<tbody>", f"<tbody {attr}>"))["error"]["code"] == 6
        for tag in ["table", "p", "h2"]:
            assert run(page=PAGE.replace(f"<{tag} ", f"<{tag} {attr} "))["error"]["code"] == 6
        assert run(page=PAGE.replace("<tr>", f"<tr {attr}>", 1))["error"]["code"] == 6
    for bad in ["", PAGE[:-8], PAGE.replace("tonnes", "kg"), PAGE.replace("17 December", "10 December"),
                PAGE.replace("Total</strong>", "Weekly</strong>"), PAGE.replace("1 October", "1 August"),
                PAGE + '<a rel="next">', PAGE.replace("<em>", "<del>")]:
        assert run(page=bad)["error"]["code"] == 6
    for value in ["", "1,00", "-1", "na", "<del>1,100</del>"]:
        partial = run(page=PAGE.replace("1,100", value))
        assert partial["meta"]["partial"] and len(partial["results"]) == 3
        assert partial["meta"]["skipped"][0]["region"] == "New South Wales"
    missing = run(page=PAGE.replace("<tr><td>Queensland</td><td>0</td><td>900</td></tr>", ""))
    assert missing["meta"]["partial"] and missing["meta"]["missing_regions"] == ["Queensland"]
    dup = run(page=PAGE.replace("Queensland", "Victoria"))
    assert dup["meta"]["skipped_count"] == 2 and len(dup["results"]) == 2
    mismatch = run(page=PAGE.replace("4,000", "4,001"))
    assert mismatch["meta"]["partial"] and mismatch["meta"]["inconsistent_totals"] == ["season_total_tonnes"]
    for exc, code in [(cli.nzfetch.FetchError("503"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4)]:
        error = run(page=exc)["error"]
        assert error["code"] == code
        if exc.retry_after:
            assert error["retry_after"] == "20"


def check_redirects():
    url = cli.INDEX
    page = INDEX
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
