#!/usr/bin/env python3
"""Offline checks of merged cells, missing assessments, notes, name spelling and failures."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
from checks import check_failures, contract, fixture, invoke  # noqa: E402

NEW = cli.URL + "annual-members-eco-lease-disclosure-as-at-30-june-2026/"
OLD = cli.URL + "annual-members-eco-lease-disclosure-as-at-30-september-2022/"


def site(old=b"", new=b""):
    """The saved pages, with one passage of the 2026 page replaced."""
    page = fixture("2026.html")
    assert old in page
    return {cli.URL: fixture("index.html"), NEW: page.replace(old, new, 1), OLD: fixture("2022.html")}


def offline():
    regression()
    data = invoke(0, site(), "list")
    rows, meta = {r["member"]: r for r in data["results"]}, data["meta"]
    assert list(rows) == ["Luxon, Christopher", "Hipkins, Chris", "Goldsmith, Paul", "Lee, Melissa", "Lu, Nancy", "McLellan, Tracey", "MacLeod, David"]
    for name, assessed, paid in (("Goldsmith, Paul", 1955, 1512), ("Lee, Melissa", 3174, 1512), ("Lu, Nancy", 1086, 756)):
        row = rows[name]  # one address and code are merged over these three members
        assert row["office_address"] == "107 Great South Road, Epsom, Auckland" and row["relationship_code"] == "(d)"
        assert (row["market_assessment_per_month"], row["actual_paid_per_month"]) == (assessed, paid)
    assert rows["MacLeod, David"]["office_address"] == "37 Gill Street, New Plymouth"
    assert rows["Luxon, Christopher"]["relationship_definition"].startswith("the member themselves")
    assert (meta["latest_data"], meta["published"], meta["updated"]) == ("2026-06-30", "2026-08-25", "2026-08-27")
    assert meta["source_url"] == NEW and meta["pdf_url"].endswith("30-june-2026.pdf") and "assure the public" in meta["purpose"]

    old = {r["member"]: r for r in invoke(0, site(), "list", "--as-at", "2022-09-30")["results"]}
    assert old["Paul Goldsmith"]["record"] == "declaration not received" and "yet to respond" in old["Paul Goldsmith"]["note"]
    pending = old["Hipkins, Chris"]
    assert pending["market_assessment_per_month"] is None and "pending" in pending["market_assessment_note"]
    assert old["Mahuta, Nanaia"]["actual_paid_per_month"] == 1065
    assert old["Mahuta, Nanaia"]["actual_paid_note"] == "Member paying to market assessment."

    luxon = invoke(0, site(), "member", "Christopher Luxon", "--all")
    assert [r["as_at"] for r in luxon["results"]] == ["2026-06-30", "2022-09-30"]  # Chris in 2022
    assert luxon["meta"]["disclosures_searched"] == ["2026-06-30", "2022-09-30"] and "pdf_url" not in luxon["meta"]
    assert len(invoke(0, site(), "member", "McLeod")["results"]) == 1
    assert len(invoke(0, site(), "member", "Lu")["results"]) == 2
    assert invoke(0, site(), "office", "new plymouth")["results"][0]["member"] == "MacLeod, David"
    none = invoke(0, site(), "member", "Swarbrick")
    assert none["results"] == [] and "not that the member has no office" in none["meta"]["notice"]

    noted = invoke(0, site(b"$1,595", b"$1,595</p><p>Market Valuation Requested July 2025"), "member", "Hipkins")["results"][0]
    assert noted["market_assessment_per_month"] == 1595 and noted["market_assessment_note"] == "Market Valuation Requested July 2025"
    for bad in (b"$1,59", b"1595", b"", b"$1,595 to $1,700"):
        broken = site(b"$1,595", bad)
        partial = invoke(0, broken, "list")["meta"]
        assert partial["partial"] and partial["skipped_count"] == 1 and "Hipkins" in partial["skipped"][0]
        assert invoke(0, broken, "member", "Lee")["results"]
        invoke(6, broken, "member", "Hipkins")
    assert invoke(0, site(b"<p>(a)</p>", b"<p>(f)</p>"), "list")["meta"]["partial"]
    for was, now in ((b"Actual paid", b"Bond paid"), (b"($ per month)", b"($ per year)"), (b"As at 30 June 2026", b"As at 30 June 2025"),
                     (b"<table", b"<div"), (b"</html>", b"")):
        invoke(6, site(was, now), "list")

    index = invoke(0, site(), "years")
    assert [(r["as_at"], r["listed_date"]) for r in index["results"]] == [("2026-06-30", "2026-08-27"), ("2022-09-30", "2022-11-30")]
    odd = site() | {cli.URL: fixture("index.html").replace(b"as at 30 June 2026", b"for this year")}
    assert invoke(0, odd, "years")["meta"]["partial"]
    invoke(6, odd, "list")
    assert invoke(0, odd, "list", "--as-at", "2022-09-30")["results"]
    invoke(6, {cli.URL: b"<html><body></body></html>"}, "years")
    assert "2026-06-30, 2022-09-30" in invoke(2, site(), "list", "--as-at", "2021-06-30")["error"]["message"]
    invoke(2, site(), "list", "--as-at", "2026")
    invoke(2, site(), "member", " ")
    invoke(2, site(), "member", "Lee", "--all", "--as-at", "2026-06-30")
    check_failures("list")


def regression():
    assert not invoke(0, site(), "member", "Goldsmithson")["results"]
    data = invoke(0, site(b"<p>Yes</p>", b"<p>No</p>"), "list")
    assert data["meta"]["partial"] and all(r["landlord_related_party"] == "Yes" for r in data["results"])
    changed = site() | {OLD: fixture("2022.html").replace(b"yet to respond", b"in a separate group")}
    assert invoke(0, changed, "list", "--as-at", "2022-09-30")["meta"]["partial"]
    invoke(6, changed, "member", "Goldsmith", "--as-at", "2022-09-30")
    missing = site() | {cli.URL: fixture("index.html").replace(b"<a href=", b"<span data-link=", 1).replace(b"</a>", b"</span>", 1)}
    invoke(6, missing, "list")
    broken = site() | {cli.URL: fixture("index.html").replace(b"as at 30 June 2026", b"unknown date")}
    invoke(6, broken, "list", "--as-at", "2026-06-30")


if __name__ == "__main__":
    raise SystemExit(contract(offline))
