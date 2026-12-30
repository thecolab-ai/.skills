#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path

from smoke_test import FIXTURES, check_fixtures, invoke
from contract_test import run_contract_test


def check_matching_and_rows():
    page = (FIXTURES / "otorohanga.html").read_text(encoding="utf-8")
    rows = invoke("otorohanga", page)["results"]
    assert invoke("  “O\u0304torohanga”  ", page)["results"] == rows
    for attr in ("rowspan='2'", "ROWSPAN=2", 'colSpan="2"', 'aria-hidden = "true"', "aria-hidden=true"):
        broken = page.replace("<td>$12.00", f"<td {attr}>$12.00", 1)
        data = invoke("otorohanga", broken)
        assert data["results"] == rows[1:], attr
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert rows[0]["activity"] in data["meta"]["skipped"][0]
    custom = page.replace("<td>$12.00", '<td data-ROWSPAN="2">$12.00', 1)
    assert invoke("otorohanga", custom)["results"] == rows
    text = page.replace("</html>", "<p>Example rel=&quot;next&quot;</p></html>")
    assert invoke("otorohanga", text)["results"] == rows
    next_page = '<a rel="alternate&#32;next" href="?page=2">More</a>'
    invoke("otorohanga", page.replace("</html>", next_page + "</html>"), 6)

    straight = page.replace("don’t", "don't")
    assert "don't charge" in invoke("otorohanga", straight)["meta"]["conditions"]
    page = (FIXTURES / "waitaki.html").read_text(encoding="utf-8")
    variant = page.replace("non-fiction", "non‑fiction").replace(" - $9", "–$9")
    data = invoke("waitaki", variant)
    assert not data["meta"]["partial"] and data["results"][25]["fee_nzd"] == "$0.10–$9.00"
    rows = invoke("waitaki", page)["results"]
    missing = page.replace("Per week", "&#8203;", 1)
    assert invoke("waitaki", missing)["results"] == rows[1:]
    truncated = page.replace("3D Printing", "3D PRINTING").replace(" per gram and $3.00 printing charge", "")
    assert invoke("waitaki", truncated)["results"] == rows[:-1]
    truncated = page.replace("Interloans", "INTERLOANS").replace("Plus charges from the lending library", "Per item")
    assert invoke("waitaki", truncated)["results"] == rows[:9] + rows[10:]
    truncated = page.replace("Cancelled library material charge", "Cancelled library material CHARGE").replace(" - $9.00", "")
    assert invoke("waitaki", truncated)["meta"]["skipped_count"] == 2
    for span in ("rowspan='7'", "rowspan=7"):
        assert invoke("waitaki", page.replace('rowspan="7"', span))["results"] == rows
    damaged = page.replace('rowspan="7"', 'rowspan="7" colspan="2"')
    assert invoke("waitaki", damaged)["results"] == rows[:10] + rows[11:]
    damaged = page.replace("<td>No Fee</td>", "", 1)
    data = invoke("waitaki", damaged)
    assert data["results"] == rows[:10] + rows[11:]
    assert data["meta"]["skipped_count"] == 1 and "Overdues" in data["meta"]["skipped"][0]
    damaged = page.replace("<td>Basis 1", '<td rowspan="2">Basis 1', 1)
    assert invoke("waitaki", damaged)["results"] == rows[:11] + rows[12:]
    duplicate = page.replace("Loan 1<", "Loān–0<")
    assert invoke("waitaki", duplicate)["meta"]["skipped_count"] == 2
    duplicate = page.replace("Basis 1", "Bāsis–0", 1)
    assert invoke("waitaki", duplicate)["meta"]["skipped_count"] == 2


if __name__ == "__main__":
    check_fixtures()
    check_matching_and_rows()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
