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
        assert rows[0]["charge"] in data["meta"]["skipped"][0]
    custom = page.replace("<td>$12.00", '<td data-ROWSPAN="2">$12.00', 1)
    assert invoke("otorohanga", custom)["results"] == rows
    text = page.replace("</html>", "<p>Example rel=&quot;next&quot;</p></html>")
    assert invoke("otorohanga", text)["results"] == rows
    next_page = '<a rel="alternate&#32;next" href="?page=2">More</a>'
    invoke("otorohanga", page.replace("</html>", next_page + "</html>"), 6)

    stock = page.replace("Stock Only", "Stock‑Only")
    assert "Stock‑Only" in invoke("otorohanga", stock)["results"][18]["area"]
    variant = (page.replace("Kāwhia", "Kawhia").replace("Ōtorohanga", "Otorohanga")
               .replace(" - ", " – ").replace("non refundable", "non‑refundable")
               .replace("On-site", "On–site").replace("Council-approved", "Council‑approved"))
    data = invoke("otorohanga", variant)
    assert not data["meta"]["partial"] and data["results"][14]["area"] == "Within Kawhia Community"
    assert "non‑refundable" in data["results"][13]["charge"]
    page = (FIXTURES / "mackenzie.html").read_text(encoding="utf-8")
    invoke("mackenzie", page.replace("2026-09-10T10:00:00+12:00", "9999-12-31T23:59:59Z"), 6)
    variant = page.replace(" - ", " — ").replace("Re-allocation", "Re‑allocation").replace("Back flow", "Back–flow")
    data = invoke("mackenzie", variant)
    assert not data["meta"]["partial"] and data["results"][6]["charge"].startswith("Re‑allocation")
    duplicate = page.replace("Back flow testing", "Back–flow installation Actual +10%")
    assert invoke("mackenzie", duplicate)["meta"]["skipped_count"] == 2


if __name__ == "__main__":
    check_fixtures()
    check_matching_and_rows()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
