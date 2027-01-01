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

    variant = page.replace("per m3", "per m³")
    data = invoke("otorohanga", variant)
    assert not data["meta"]["partial"] and data["results"][-1]["fee_nzd"].endswith("per m³")
    page = (FIXTURES / "palmerston-north.html").read_text(encoding="utf-8")
    rows = invoke("palmerston-north", page)["results"]
    missing = page.replace("New or renewed", "&#8203;")
    assert invoke("palmerston-north", missing)["results"] == rows[1:]
    for name in ("Palmerston North", "‘Palmerston–North’", "PALMERSTON‑NORTH"):
        assert invoke(name, page)["results"] == rows
    page = (FIXTURES / "tauranga.html").read_text(encoding="utf-8")
    variant = page.replace("Suspended solids", "Suspended–solids")
    data = invoke("tauranga", variant)
    assert not data["meta"]["partial"] and "Unit not stated" in data["results"][1]["description"]
    missing = page.replace("Staff A", "&#8203;")
    assert invoke("tauranga", missing)["meta"]["skipped_count"] == 1
    duplicate = page.replace("Staff B", "Stāff–A")
    assert invoke("tauranga", duplicate)["meta"]["skipped_count"] == 2


if __name__ == "__main__":
    check_fixtures()
    check_matching_and_rows()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
