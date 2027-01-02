#!/usr/bin/env python3
"""Offline checks of prices, the conflicting second page, hours, gaps and failures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402

PAGE, MAP = {cli.PRICES: saved("prices.html")}, {cli.SITEMAP: saved("sitemap.xml")}
ALL = {**PAGE, **MAP, cli.CHILDREN: saved("children.html")}
OPEN = {cli.HOURS: saved("hours.html")}


def changed(url, *pairs):
    text = ALL[url]
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new, 1)
    return {**ALL, url: text}


def price(data, patient, card, age):
    row, = [r for r in data["results"] if r["kind"] == "price" and (r["patient"], r["card"], r["age"]) == (patient, card, age)]
    return row


def missing(status):
    problem = cli.nzfetch.UnexpectedReply(f"HTTP {status}")
    problem.status = status
    return problem


def check():
    data = ask(ALL, "prices")
    assert len(data["results"]) == 15 and not data["meta"]["partial"] and data["meta"]["latest_data"] == "2026-07-31"
    # One enrolled cell holds two prices. A free one is for every card.
    assert price(data, "Enrolled Patients", "with CSC", "18y+")["amount_nzd"] == 25.0
    assert price(data, "Enrolled Patients", "without CSC", "14-17y")["amount_nzd"] == 35.0
    assert price(data, "Enrolled Patients", None, "Under 14y")["printed"] == "FREE"
    assert price(data, "Casual Patients", "without CSC", "18y+")["amount_nzd"] == 79.0
    assert price(data, "Visitors to NZ", None, "Under 14y")["amount_nzd"] == 250.0
    extra = data["results"][-1]
    assert extra["kind"] == "surcharge" and extra["amount_nzd"] == 10.0 and "excludes Under 14" in extra["text"]

    # Bettr's page about children shows other prices. Both are given and the conflict is named.
    child = price(data, "Casual Patients", "without CSC", "Under 14y")
    assert child["amount_nzd"] == 0.0 and child["other_page_price"] == "$30"
    assert "other_page_price" not in price(data, "Casual Patients", "without CSC", "18y+")
    assert "CONFLICT" in str(data["meta"]["notes"]) and "2025-07-01" in str(data["meta"]["notes"])
    assert "[other Bettr page: $30]" in ask(ALL, "prices", text=True)
    visitors = ask(ALL, "prices", "--patient", "visitors")
    assert len(visitors["results"]) == 4 and "CONFLICT" not in str(visitors["meta"]["notes"])
    ask(ALL, "prices", "--patient", "tourist", code=2)
    agreed = ask({**ALL, cli.CHILDREN: ALL[cli.PRICES]}, "prices")
    assert "CONFLICT" not in str(agreed["meta"]["notes"])
    gone = ask({**ALL, cli.CHILDREN: missing(404)}, "prices")
    assert not gone["meta"]["partial"] and len(gone["results"]) == 15
    for problem in (missing(500), "<html>maintenance</html>"):
        unsure = ask({**ALL, cli.CHILDREN: problem}, "prices")
        assert unsure["meta"]["partial"] and "could not be compared" in str(unsure["meta"]["notes"])

    # Gaps: one odd cell or row is named and the rest is still given.
    odd = ask(changed(cli.PRICES, ("$79", "from $79")), "prices")
    assert odd["meta"]["partial"] and "from $79" in odd["meta"]["skipped"][0] and len(odd["results"]) == 14
    label = ask(changed(cli.PRICES, ("(with CSC)", "(with Gold Card)")), "prices")
    assert label["meta"]["skipped_count"] == 1 and "Gold Card" in label["meta"]["skipped"][0]
    quiet = ask(changed(cli.PRICES, ("surcharge", "extra")), "prices")
    assert quiet["meta"]["partial"] and "surcharge" in quiet["meta"]["skipped"][0]
    undated = ask({**ALL, cli.SITEMAP: missing(404)}, "prices")
    assert "latest_data" not in undated["meta"] and "date of the page is unknown" in str(undated["meta"]["notes"])
    # One odd stamp costs only its own page the date. "Z" is read on every supported Python.
    stamps = MAP[cli.SITEMAP]
    odd = ask({**ALL, cli.SITEMAP: stamps.replace("2025-06-30T17:29:10+00:00", "soon")}, "prices")
    assert odd["meta"]["latest_data"] == "2026-07-31"
    assert ask({**ALL, cli.SITEMAP: stamps.replace("+00:00", "Z")}, "prices")["meta"]["latest_data"] == "2026-07-31"
    # A price the second page lacks was not compared. One price for every card is compared with each card's price.
    gap = ask({**ALL, cli.CHILDREN: ALL[cli.CHILDREN].replace("$79", "ask us")}, "prices")
    assert "Not compared" in str(gap["meta"]["notes"]) and "Casual Patients, without CSC, 18y+" in str(gap["meta"]["notes"])
    assert "Not compared" not in str(data["meta"]["notes"])
    ask(changed(cli.PRICES, ("Patient Type", "Who")), "prices", code=6)
    ask({**ALL, cli.PRICES: ALL[cli.PRICES][:900]}, "prices", code=6)

    data = ask({**OPEN, **MAP}, "hours")
    assert [r["text"] for r in data["results"]] == ["24 hours a day", "7 days a week", "365 days a year", "Nationwide access"]
    assert data["meta"]["latest_data"] == "2025-07-01"
    shut = ask({cli.HOURS: saved("hours.html").replace("365 days a year", "Closed on Christmas Day"), **MAP}, "hours")
    assert [r["text"] for r in shut["results"]][2:] == ["Closed on Christmas Day", "Nationwide access"]
    ask({cli.HOURS: saved("hours.html").replace("24 hours a day", "Hours vary"), **MAP}, "hours", code=6)

    # Only the page that holds the answer can stop it.
    for url, command in ((cli.PRICES, "prices"), (cli.HOURS, "hours")):
        with_rest = {**ALL, **OPEN}
        cli_fetch = {url: with_rest.pop(url)}
        network_errors(cli_fetch, command)


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
