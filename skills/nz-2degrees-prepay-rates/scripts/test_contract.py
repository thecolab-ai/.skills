#!/usr/bin/env python3
"""Offline prepay rate and CLI checks."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23), final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


def check_fixtures():
    data = run(final=cli.URL + "/")
    run(final=cli.URL + "/archive", code=6)
    meta = data["meta"]
    assert meta["latest_data"] == "2026-03-16" and meta["terms_from"] == "2024-05-20"
    assert meta["total"] == meta["returned"] == 19 and meta["paging_complete"]
    assert meta["gst_included"] and "Visitor SIM" in meta["conditions"][2]
    assert [r["rate"] for r in run("--service", "DATA")["results"]] == ["No charge", "$0.39 per MB"]
    assert run("--service", "018")["results"][0]["rate"] == "$2.30 per call"
    assert run("--service", "Satellite")["results"][1]["rate"] == "$1.60 per SMS"
    for term in ("", " ", "unlisted"):
        run("--service", term, code=2)
    run("--page", "2", code=2)
    run(page=PAGE.replace("</html>", '<a href="?page=2">2</a>' + "</html>"), code=6)
    run(today=date(2025, 1, 1), code=6)
    assert "unknown" in run(today=date(2028, 1, 1))["meta"]["warning"]
    for service in ("Calls to 0868", "SMS to 233", "Meet Me 083032", "Meet Me Collect 083033"):
        row, = [line for line in PAGE.splitlines() if service in line]
        run(page=PAGE.replace(row, ""), code=6)
    numbers = PAGE.replace("Emergency Services test", "Emergency Services texts to 7233")
    numbers = numbers.replace("Customer Care example", "Customer Care 200, 0800 022 022")
    assert [r["service"] for r in run("--service", "233", page=numbers)["results"]] == ["Example SMS to 233"]
    assert run("--service", "0800–022022", page=numbers)["results"][0]["service"].startswith("Customer Care")
    assert run("--service", "New Zealand")["results"][0]["service"].startswith("Voice call to NZ")
    for label in ("", "Example SMS to 233"):
        broken = numbers.replace("Example SMS to 233</td><td>Free", label + "</td><td>unknown")
        run("--service", "233", page=broken, code=6)
    for fragment in ("08303", "0800 022", "022"):
        match = run("--service", fragment, page=numbers)
        assert len(match["results"]) == (2 if fragment == "08303" else 1)
        assert "fragment" in match["meta"]["warning"]
    tollfree = numbers.replace("Tollfree test", "Tollfree 0800 and 0508")
    assert len(run("--service", "0800", page=tollfree)["results"]) == 2
    run(page=PAGE.replace("</tbody>", "<td>extra rate</td></tbody>"), code=6)
    run(page=PAGE + '<a href="/rates/page/2/">Next</a>', code=6)
    for term in ("text", "texts", "SMS"):
        matches = run("--service", term)["results"]
        assert len(matches) == 3 and matches[0]["service"] == "SMS to any destination"
    for broken in (PAGE.replace("$0.39", ""), PAGE.replace("per MB", "per SMS")):
        partial = run(page=broken)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 19
        assert meta["skipped"] == ["Mobile data"] and "Mobile data" in meta["warning"]
        assert len(partial["results"]) == 18
        remaining = run("--service", "data", page=broken)["results"]
        assert remaining == [{"service": "Data associated with MMS", "rate": "No charge"}]
        run("--service", "Mobile data", page=broken, code=6)
    assert run(page=PAGE.replace("<td>Mobile data</td>", "<td></td>"))["meta"]["skipped"] == ["row 9"]
    missing_cells = run(page=PAGE.replace("<td>Free</td>", ""), today=date(2028, 1, 1))
    assert missing_cells["meta"]["skipped_count"] == 5 and "unknown" in missing_cells["meta"]["warning"]
    for bad in ("", PAGE[:-10],
                PAGE.replace("incl.", "excl."), PAGE.replace("Visitor SIM", "Extra SIM"),
                PAGE.replace("16 March", "19 March"), PAGE.replace("Satellite calls", "Voice"),
                PAGE.replace("Satellite calls test", "Customer Care example"), PAGE + '<a rel = next>'):
        run(page=bad, code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
