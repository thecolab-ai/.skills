#!/usr/bin/env python3
"""Offline Energy directory and command tests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "tests/fixtures"
# Use the first and final page excerpts as a two-page search.
FIRST = (FILES / "page0.html").read_text().replace("page=3", "page=1")
LAST = (FILES / "page3.html").read_text().replace("page=2", "page=0").replace(">4</span>", ">2</span>")


def run(code, *args, pages=(FIRST, LAST)):
    out = io.StringIO()
    with patch.object(cli, "SIZE", 2), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=pages) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_count == 2 and fetch.call_args.args[0].endswith("page=1")
        assert payload["meta"]["total"] == 3 and payload["meta"]["paging_complete"]
        assert payload["meta"]["latest_data"] is None
    return payload


def fixtures():
    wa = run(0, "wa")
    assert wa["meta"]["returned"] == 2 and wa["results"][0]["locations"] == ["WA"]
    assert wa["results"][0]["title"] == "Account Establishment Fee Rebate - Electricity"
    assert len(wa["results"][1]["locations"]) == 8
    selected = run(0, "NSW", "--keyword", "Hunter REGION")
    assert selected["meta"]["returned"] == 1 and selected["results"][0]["title"].startswith("ZapCat")
    run(2, "NZ", pages=[])
    run(2, "VIC", "--keyword", " ", pages=[])
    run(2, "ACT", "--keyword", "electricity account")
    for bad in ("", FIRST, LAST[:-15], LAST.replace("NSW", "NEW"), LAST.replace("Program:", "Title:"),
                LAST.replace("Go to previous page", "Go back"), LAST.replace("ZapCat home electrification program", ""),
                LAST.replace("zapcat-home-electrification-program", "australasian-recycling-label")):
        run(6, "WA", pages=[FIRST, bad])
    for link in ("<a class='next page-numbers' href='?page=2'>3</a>", "<link href='?page=2' rel=next>"):
        run(6, "WA", pages=[FIRST, LAST.replace("</html>", link + "</html>")])
    run(6, "WA", pages=[FIRST.replace("<html>", "<html><link rel='next' href='?page=5'>")])
    run(6, "WA", pages=[FIRST.replace('class="views-row"', 'class="moved"', 1)])
    run(4, "WA", pages=[cli.nzfetch.Blocked("403")])
    run(5, "WA", pages=[FIRST, cli.nzfetch.FetchError("timeout")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, "WA", pages=[FIRST, limited])["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture directory listings, locations, paging and failures")
