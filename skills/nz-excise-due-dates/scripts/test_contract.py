#!/usr/bin/env python3
"""Offline checks of the three calendars, misprinted dates and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

SITE = {cli.URL: read("page.html"), customs.SITEMAP: read("sitemap.xml")}


def edited(old: str, new: str, count: int = -1) -> dict:
    page = SITE[cli.URL].decode()
    assert old in page, old
    return {**SITE, cli.URL: page.replace(old, new, count).encode()}


def check_fixtures() -> int:
    def dates(*args, site=SITE):
        return ask("dates", *args, site=site)["results"]
    row, = dates("--removed", "2026-12", "--cycle", "monthly")
    assert (row["entry_due_date"], row["payment_due_fuel_tobacco_date"], row["payment_due_alcohol_date"]) == (
        "2027-01-25", "2027-01-25", "2027-01-29") and row["problems"] == []
    assert dates("--removed", "2026-11")[0]["payment_due_alcohol"] == "15 January 2027"

    # Customs prints two entry dates in the wrong year. They stay as printed, flagged and without a usable date.
    data = ask("dates", "--removed", "2027-02", "--product", "alcohol", site=SITE)
    row, = data["results"]
    assert row["entry_due"] == "19 March 2026" and row["entry_due_date"] is None and row["payment_due_alcohol_date"] == "2027-03-31"
    assert "before the end of the removal period" in row["problems"][0] and "Check it with Customs" in " ".join(data["meta"]["notes"])
    assert "payment_due_fuel_tobacco" not in row
    everything = ask("dates", site=SITE)
    assert [r["goods_removed"] for r in everything["results"] if r["problems"]] == ["February 2027", "April 2027"]
    assert [r["cycle"] for r in everything["results"]].count("monthly") == 12 and everything["meta"]["total"] == 15
    assert everything["meta"]["partial"] is False and everything["meta"]["latest_data"] == "2026-08-17"

    fuel, = dates("--removed", "2026-07", "--product", "fuel")
    assert fuel["payment_due_fuel_tobacco"] == "21 August 2026" and "payment_due_alcohol" not in fuel
    half, = dates("--removed", "2026-03", "--cycle", "six-monthly")
    assert half["goods_removed"] == "January 2026 - June 2026" and half["payment_due_alcohol_date"] == "2026-07-31"
    # A month outside the calendar is a real "not published", with the period that is.
    none = ask("dates", "--removed", "2027-02", "--cycle", "annual", site=SITE)
    assert none["results"] == [] and "covers goods removed from 2025-07-01 to 2026-06-30" in none["meta"]["notes"][0]

    # One odd row or one lost calendar does not cost the rest.
    odd = ask("dates", site=edited("<td>July 2026</td>", "<td>Jul-Aug</td>", 1))
    assert odd["meta"]["partial"] and odd["meta"]["skipped"] == 1 and odd["meta"]["total"] == 14 and "Jul-Aug" in odd["meta"]["notes"][0]
    blank = dates("--removed", "2026-08", "--cycle", "monthly", site=edited("<td>21 September 2026</td>", "<td>TBC</td>", 1))
    assert blank[0]["entry_due"] == "TBC" and blank[0]["entry_due_date"] is None and "not a date" in blank[0]["problems"][0]
    gone = edited("12 monthly lodgement", "Yearly lodgement")
    lost = ask("dates", "--removed", "2026-08", site=gone)
    assert len(lost["results"]) == 1 and lost["meta"]["partial"] and any("annual calendar" in n for n in lost["meta"]["notes"])
    ask("dates", "--cycle", "annual", site=gone, code=6)
    ask("dates", "--cycle", "monthly", site=edited("Payment due (Alcohol)", "Amount"), code=6)

    text = ask("rules", site=SITE)["results"]
    assert any("15th working day of the month following the removal of goods" in r["text"] for r in text)
    assert any(r["heading"].startswith("Penalties") for r in text) and not any("21 August 2026" in r["text"] for r in text)
    for args in (("dates", "--removed", "2026-13"), ("dates", "--removed", "December"), ("dates", "--cycle", "weekly"),
                 ("dates", "--product", "wine"), ("dates", "--product", "fuel", "--cycle", "annual"), ("dates", "--removed", ""), ()):
        ask(*args, site=SITE, code=2)
    return check_failures("dates", site=SITE, url=cli.URL) + check_failures("rules", site=SITE, url=cli.URL)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
