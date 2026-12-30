#!/usr/bin/env python3
"""Check the OCR pass-through comparisons without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/ocr.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, year=2026):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-16" and meta["ocr_review"] == "2026-12-09"
    assert meta["ocr_at_review"] == "3.00%" and meta["timezone"] == "Pacific/Auckland"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 16
    assert "80%" in meta["profiles"]["mortgage"] and "electronically" in meta["profiles"]["savings"]
    assert "100 days" in invoke(year=2027)["meta"]["notice"]
    mortgage, savings = invoke("--bank", "ŚBS")["results"]
    assert mortgage["after"] == "6.59%" and mortgage["new_customers"]["date"] == "2026-12-11"
    assert mortgage["existing_customers"] == dict(date="2027-01-11", days_since_review=33)
    assert savings["change"] == "0.00%" and savings["new_customers"] is None
    bnz, = invoke("--kind", "savings", "--bank", "bnz")["results"]
    assert bnz["product"] == "No product available" and bnz["before"] is None
    invoke("--bank", "missing", expected=2)
    invoke("--kind", "fixed", expected=2)
    invoke("--page", "2", expected=2)
    invoke(page=PAGE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>'), expected=6)
    invoke(page=PAGE.replace('</html>', '<a href="?page=2">2</a></html>'), expected=6)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("December 2026", "December 2024"),
                 PAGE.replace("December 2026", "December 2027"), PAGE.replace("Days since", "Days from"),
                 PAGE.replace("Product", "Item"), PAGE.replace("Historical Data", ""),
                 PAGE.replace("<td>0.00%</td>", "<td>0.00%</td></tr>"),
                 PAGE.replace("</table>", ""), PAGE + '<a rel="next">Next</a>'):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


def check_comparison():
    for name, bank in [("Bank of New Zealand", "BNZ"), ("Southland Building Society", "SBS"),
                       ("The Cō‑operative Bank Limited", "Co-operative"), ("Co-operative Bank", "Co-operative")]:
        assert [r["bank"] for r in invoke("--bank", name)["results"]] == [bank, bank]
    assert invoke()["meta"]["ocr_change"] is None
    for move in ("+0.25%", "-0.50%", "0.00%"):
        page = PAGE.replace("</h5>", f"</h5>\nOCR {move}</div>", 1)
        assert invoke(page=page)["meta"]["ocr_change"] == move
        with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--bank", "ASB"]) == 0
        assert f"OCR change {move}" in out.getvalue()
        invoke(page=page.replace("</div>", "</div></h5>OCR +1.25%</div>", 1), expected=6)
    for old, new, bank, kind, count in [
        ("11-Dec-26", "10-Dec-26", "ANZ", "mortgage", 1),
        ("6.54%", "6.54", "ANZ", "mortgage", 1),
        ("No product available", "Other", "BNZ", "savings", 1),
        ("SBS Bank", "Kiwibank Limited", "Kiwibank", "mortgage", 2),
        ("<td>Residential</td>", "", "SBS", "mortgage", 1),
        ("iSave", "iSav�", "SBS", "savings", 1),
        ("SBS Bank", "New entity", None, "mortgage", 1),
    ]:
        page = PAGE.replace(old, new, 1)
        data = invoke(page=page)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == count
        assert meta["returned"] == len(data["results"]) == 16 - count and meta["total"] == 16
        assert all(r["bank"] == bank and r["kind"] == kind and r["entity"] in meta["notice"]
                   for r in meta["skipped"])
        if bank:
            assert len(invoke("--bank", bank, page=page)["results"]) == 1
            assert invoke("--bank", bank, "--kind", kind, page=page, expected=6)["meta"]["partial"]
    invoke(page=PAGE.replace("%</td>", "</td>").replace("No product available", "Other"), expected=6)


def check_paged_path():
    for suffix in ("?page=2", "?sort=name&amp;page=2"):
        link = f'<a href="{cli.SOURCE_URL}{suffix}">2</a>'
        invoke(page=PAGE.replace("</html>", link + "</html>"), expected=6)


def check_missing_entity():
    page = PAGE.replace("<td>SBS Bank</td>", "")
    meta = invoke(page=page)["meta"]
    skipped, = meta["skipped"]
    assert skipped["entity"] is None and skipped["bank"] is None
    assert "Residential" not in meta["notice"]
    invoke("--bank", "SBS", "--kind", "mortgage", page=page, expected=6)


def check_encoded_move():
    page = PAGE.replace("</h5>", "</h5>OCR&nbsp;&minus;0.25%</div>", 1)
    assert invoke(page=page)["meta"]["ocr_change"] == "−0.25%"


def check_redirects():
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.SOURCE_URL + "/")):
        assert cli.lookup([])["results"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.SOURCE_URL.rstrip("/") + "/other")):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_paged_path()
    check_missing_entity()
    check_encoded_move()
    check_comparison()
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
