#!/usr/bin/env python3
"""Deterministic stock and filter checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, PATH, check_fixture


def run(args, code, page=SAMPLE):
    output = StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    url = cli.BASE + PATH
    item = run([url, "--store", "EXAM", "--code", "124"], 0)
    assert item["meta"]["total"] == 4 and item["meta"]["returned"] == 1
    assert item["results"][0]["stock"] == "Low Stock" and item["meta"]["source_url"] == url
    notice = '<p id="avalibility-text" class="selected-variant">Sample warehouse notice.</p>'
    accessory = SAMPLE.replace(notice, '</div></div><div id="finance-options"></div>')
    data = run([url], 0, accessory)
    assert data["meta"]["warehouse_notice"] is None and len(data["results"]) == 4
    assert item["meta"]["warehouse_notice"] == "Sample warehouse notice."
    run([url], 6, accessory.replace("</div>\n<div class=\"stock-holding", "<div class=\"stock-holding", 1))
    for args in (["//example.org"], ["https://example.org" + PATH], [url + "?q=1"],
                 [url, "--store", "missing"], [url, "--code", "126"], [url, "--page", "2"]):
        run(args, 2)
    for old, new in (("fa-check", "fa-unknown"), ("Example", "Another"), ("</span>", ""),
                     ("Low Stock", "Backorder"), ("Logistics Centre", "Other")):
        result = run([url], 0, SAMPLE.replace(old, new, 1))
        assert result["meta"]["partial"] and result["meta"]["total"] == 4
        assert len(result["results"]) >= 3
    unnamed = SAMPLE.replace('"name":"Sample S"', '"name":null')
    result = run([url, "--code", "125"], 0, unnamed)
    assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 2
    assert result["meta"]["total"] == 4 and result["meta"]["returned"] == 2
    assert result["meta"]["skipped"] == ["124 (Logistics Centre, missing variation name)",
                                         "124 (Example, missing variation name)"]
    assert {row["variation"] for row in result["results"]} == {"Sample M"}
    run([url, "--code", "124"], 6, unnamed)
    run([url], 6, unnamed.replace("Sample M", " "))
    mixed = run([url], 0, unnamed.replace("Low Stock", "Unknown"))
    assert mixed["meta"]["skipped_count"] == 2 and mixed["meta"]["total"] == 4
    for broken in ("Sample \ufffd", "\u200b"):
        unreadable = SAMPLE.replace("Sample S", broken)
        assert run([url], 0, unreadable)["meta"]["skipped_count"] == 2
        run([url, "--code", "124"], 6, unreadable)
        run([url], 6, SAMPLE.replace("Sample Bike", broken))
        store = SAMPLE.replace(">Example<", ">" + broken + "<", 1)
        assert run([url], 0, store)["meta"]["skipped_count"] == 1
    assert run([url, "--store", "Ēxāmple"], 0)["meta"]["returned"] == 2
    # JSON can decode an isolated surrogate that cannot be printed as UTF-8.
    invalid_unicode = SAMPLE.replace("Sample S", r"Sample \ud800")
    assert run([url], 0, invalid_unicode)["meta"]["skipped_count"] == 2
    damaged = SAMPLE.replace('<div class="col-8"><p class="m-0">Logistics Centre</p></div>', '', 1)
    result = run([url], 0, damaged)
    assert result["meta"]["skipped"] == ["125 row 1 (unknown store)"]
    assert result["meta"]["missing_locations"] == ["125 (Logistics Centre)"]
    assert result["meta"]["partial"] and len(result["results"]) == 3
    assert run([url, "--store", "Exam", "--code", "125"], 0, damaged)["results"][0]["stock"] == "Out of stock"
    dup = run([url], 0, SAMPLE.replace(">Example<", ">Logistics Centre<", 1))
    assert len(dup["results"]) == 2 and dup["meta"]["partial"]
    assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["total"] == 4
    assert dup["meta"]["missing_locations"] == ["125 (Example)"]
    run([url, "--store", "Exam", "--code", "124"], 6, SAMPLE.replace("Low Stock", "?"))
    for old, new in (("</html>", ""),
                     ("'125'", "'124'"),
                     ("stock-holding", "changed"), ('"productID":123', '"productID":321'),
                     ('"id":124', '"id":140')):
        run([url], 6, SAMPLE.replace(old, new, 1))
    hidden = SAMPLE.replace('<div class="stock-holding"', '<!--<div class="stock-holding"', 1)
    run([url], 6, hidden.replace('<p id="avalibility-text"', '--><p id="avalibility-text"'))
    run([url], 6, "")
    run([url], 5, cli.nzfetch.FetchError("timeout"))
    run([url], 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run([url], 4, limited)["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.BASE + PATH
    for final, code in ((url + "/", 0), (cli.BASE, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/html", final)):
            assert cli.lookup([url]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["stock tables", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
