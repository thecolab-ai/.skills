#!/usr/bin/env python3
"""Offline levy schedule and CLI checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/work.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23), redirect=False):
    final_url = cli.URL + ("other" if redirect else "")
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final_url)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-04-01" and not meta["gst_included"] and meta["total"] == 2
    first, second = data["results"]
    assert first["code"] == "25491" and first["nzd_per_100"] == "0.45" and first["schedule"] == 2
    assert second["nzd_per_100"] == "1.00" and second["tax_year"] == "2026/27"
    assert run("--industry", "CLEANING")["results"] == [second]
    assert run("--code", "78660", "--year", "2025")["results"][0]["nzd_per_100"] == "1.03"
    assert run(today=date(2027, 3, 31))["results"][1] == second
    assert run(today=date(2027, 4, 1))["results"][1]["nzd_per_100"] == "1.05"
    run(today=date(2028, 4, 1), code=2)
    for args in (["--year", "2028"], ["--industry", "unknown"], ["--industry", " "],
                 ["--code", "1234"], ["--code", "00000"], ["--page", "2"]):
        run(*args, code=2)
    for year in ("2026/27", "2026–27", "2026-2027"):
        assert run("--year", year, "--industry", "“Clēaning services & Facilities”")["results"] == [second]
    assert run("--industry", "cleaning services&facilities")["results"] == [second]
    # A different sort order in one published year used to work.
    blocks = re.findall(r"<tr>\s*<td.*?</tr>", PAGE, re.S)
    reordered = PAGE.replace(blocks[2], "SWAP").replace(blocks[3], blocks[2]).replace("SWAP", blocks[3])
    assert run(page=reordered)["results"] == [second, first]
    assert run("--year", "2025", page=reordered)["results"] == run("--year", "2025")["results"]
    # A missing price in another year does not erase the unit's identity.
    missing = PAGE.replace("0.39", "").replace("0.47", "")
    assert run(page=missing)["results"] == [first, second]
    for malformed in ("2026/", "-2026", "2026--27", "2026//27"):
        run("--year", malformed, code=2)
    sand = PAGE.replace("Adhesive manufacturing", "Mineral sand mining")
    assert run("--industry", "&", page=sand)["results"] == [second]
    assert run("--industry", "and", page=sand)["results"][0]["classification"] == "Mineral sand mining"
    literal = PAGE.replace("Adhesive manufacturing", "R&D")
    assert run("--industry", "R&D", page=literal)["results"][0]["classification"] == "R&D"
    run("--year", "2026/28", code=2)
    run(page=PAGE.replace("</th>\n</tr>", "</th>\n</tr><tbody hidden>"), code=6)
    for value in ("<del>1.00</del>", "", "-1.00", "TBC"):
        broken = PAGE.replace("1.00", value)
        result = run(page=broken)
        assert result["results"] == [first]
        info = result["meta"]
        assert info["partial"] and info["total"] == 2 and info["returned"] == info["skipped_count"] == 1
        assert "78660" in info["skipped"][0] and "Cleaning" in info["skipped"][0]
        run("--code", "78660", page=broken, code=6)
        run("--industry", "cleaning", page=broken, code=6)
        assert run("--year", "2025", page=broken)["meta"]["skipped"] == []
    output = io.StringIO()
    broken = PAGE.replace("1.00", "TBC")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.URL)), \
            redirect_stdout(output):
        assert cli.main(["--year", "2026/27"]) == 0
    assert "Skipped 1" in output.getvalue() and "78660 Cleaning" in output.getvalue()
    assert "25491 | Adhesive manufacturing | 0.45" in output.getvalue()
    for odd in (PAGE.replace("_col3", "_col2", 1), PAGE.replace("0.39", ""),
                PAGE.replace("Adhesive", "Other", 1)):
        assert run(page=odd)["results"] == [first, second]
        partial = run("--year", "2025", page=odd)
        assert partial["meta"]["skipped_count"] == 1 and partial["results"][0]["code"] == "78660"
    for odd in (PAGE.replace("78660", "25491", 1), PAGE.replace("78660", "78661", 1)):
        assert run("--year", "2025", page=odd)["results"][0]["code"] == "25491"
        assert run("--year", "2025", page=odd)["meta"]["skipped_count"] == 1
    for bad in (PAGE.replace("<tr>", "<tr hidden>"), PAGE.replace("78660", "25491"),
                PAGE.replace("0.45", "").replace("1.00", ""), PAGE.replace("</tr>", "", 1),
                PAGE[:-10], PAGE.replace("2026/27", "2027/28"), PAGE.replace("In force", "Revoked"),
                PAGE.replace("April 2026", "April 2027"), PAGE.replace("$100", "$1000"),
                PAGE.replace("exclusive", "inclusive"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=PAGE.replace("</html>", "<link rel = 'next'></html>"), code=6)
    run(redirect=True, code=6)
    run(page="", code=4)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
