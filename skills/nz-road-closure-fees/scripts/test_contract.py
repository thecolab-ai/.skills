#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path

from smoke_test import FIXTURES, check_fixtures, invoke
from contract_test import run_contract_test


def council_names_and_labels():
    page = (FIXTURES / "manawatu.html").read_text()
    rows = invoke("manawatu", page)["results"]
    for council in ("Manawatū District Council", "“Manawatu”", "Manawatū–District"):
        assert invoke(council, page)["results"] == rows
    invoke("Manawatu-Wanganui", page, 2)
    page = (FIXTURES / "mackenzie.html").read_text().replace("&rsquo;", "'").replace("&ndash;", "-")
    data = invoke("mackenzie", page)
    assert data["meta"]["returned"] == 5 and "days' notice" in data["results"][2]["charge"]
    assert invoke("mackenzie", page.replace("42 days", "12 days"))["meta"]["skipped_count"] == 3
    page = (FIXTURES / "otorohanga.html").read_text().replace("–", "-").replace("Bond -", "Bond —")
    page = page.replace("non-commercial", "non‑commercial")
    data = invoke("“Ōtorohanga”", page)
    assert data["meta"]["returned"] == 10 and data["results"][3]["section"] == "Other Events - Sealed Roads"
    assert "Bond —" in data["results"][3]["charge"]
    page = (FIXTURES / "waitaki.html").read_text().replace(" - Events", " – Events")
    data = invoke("waitaki", page)
    assert data["meta"]["returned"] == 4 and "– Events" in data["results"][0]["section"]


def incomplete_pages():
    page = (FIXTURES / "mackenzie.html").read_text()
    for extra in ('<a href="?page=2">2</a>', '<a href="/more">Next</a>',
                  '<p>Service temporarily unavailable</p>'):
        invoke("mackenzie", page.replace("</html>", extra + "</html>"), 6)
    invoke("mackenzie", page.replace("<th>", '<th rowspan="2">', 1), 6)


def hidden_price():
    page = (FIXTURES / "mackenzie.html").read_text()
    original = invoke("mackenzie", page)["results"]
    amount = original[0]["fee_nzd"]
    for hidden in (f"<template>{amount}</template>", f'<span class="hidden">{amount}</span>'):
        result = invoke("mackenzie", page.replace(amount, hidden, 1))
        assert result["meta"]["skipped_count"] == 1 and result["results"] == original[1:]



def invalid_notice():
    page = (FIXTURES / "mackenzie.html").read_text().replace("42 days", "−42 days")
    assert invoke("mackenzie", page)["meta"]["skipped_count"] == 3


def visibility():
    # A fallback message in a script is not a displayed service outage.
    script = '<script>const message = "Service temporarily unavailable";</script>'
    page = (FIXTURES / "mackenzie.html").read_text()
    data = invoke("mackenzie", page.replace("</html>", script + "</html>"))
    assert data["results"] == invoke("mackenzie", page)["results"]


def multiple_roads():
    page = (FIXTURES / "waitaki.html").read_text()
    title = "Multiple road closures (Base fee + $12 / extra each additional road to be closed)"
    damaged = page.replace(title, "multiple road closures")
    assert invoke("waitaki", damaged)["meta"]["skipped_count"] == 1


if __name__ == "__main__":
    visibility()
    multiple_roads()
    incomplete_pages()
    hidden_price()
    invalid_notice()
    council_names_and_labels()
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
