#!/usr/bin/env python3
"""Offline checks of amounts, GST wording, conditions, page dates, partial answers and failures."""
import json
from pathlib import Path

import cli
from fake_web import Site, failures, fixture, run
import web

from contract_test import audit_skill

PAGES = {address: fixture(f"{name}.html") for name, (address, _) in cli.PAGES.items()}


def swap(name, old, new):
    address = cli.PAGES[name][0]
    assert old in PAGES[address], old
    return Site({**PAGES, address: PAGES[address].replace(old, new)})


def figures(data):
    return [(row["page"], item["amount"], item["gst"]) for row in data["results"] for item in row["amounts"]]


def checks():
    none = "not stated beside this figure"
    data = run(cli, ["amounts", "childrens-glasses"], Site(PAGES))
    assert figures(data) == [("childrens-glasses", amount, gst) for amount, gst in (
        ("$287.50", "including"), ("$287.50", none), ("$138.00", "including"), ("$51.11", "including"))]
    assert "does not roll over" in data["results"][0]["text"][-1] and data["results"][0]["page_updated"] == "2024-10-22"
    assert "Not updated for more than a year: childrens-glasses (2024-10-22)" in data["meta"]["warnings"][0]

    # The subsidy comes with its conditions, and shop prices stay under their own heading.
    data = run(cli, ["amounts", "hearing-aids"], Site(PAGES))
    first = data["results"][0]
    assert figures(data)[0] == ("hearing-aids", "$511.11", "including") and first["heading"] == "The Hearing Aid Subsidy Scheme"
    assert "- are over the age of 16" in first["text"] and any("no more than once every six years" in line for line in first["text"])
    assert [row["heading"] for row in data["results"][1:]] == ["The different types of hearing aids", "1. How much will I need to pay for my hearing aids?"]
    assert len(data["results"][1]["table"]) == 3

    data = run(cli, ["amounts", "home-modifications", "cost-contributions", "income-test", "income-test"], Site(PAGES))
    assert {item[1:] for item in figures(data)} == {("$200", none), ("$1,000", "excluding"), ("$15,334", "including"), ("$8,076", "including"), ("$8,076", none)}
    assert data["meta"]["oldest_page"] == "2024-10-18" and data["meta"]["latest_data"] == "2024-12-05" and len(data["meta"]["pages_read"]) == 3
    site = Site(PAGES)
    data = run(cli, ["amounts"], site)
    assert site.calls[:5] == list(PAGES) and data["meta"]["total"] == len(data["results"]) == 11

    data = run(cli, ["read", "income-test", "guardians"], Site(PAGES))
    assert [row["heading"] for row in data["results"]] == ["What is covered in the income and cash asset test?"]
    assert len(run(cli, ["read", "cost-contributions"], Site(PAGES))["results"]) == 6
    data = run(cli, ["read", "hearing-aids", "zebra"], Site(PAGES))
    assert data["results"] == [] and data["meta"]["total"] == 0 and "does not mean" in data["meta"]["warnings"][-1]

    # One page down is a named gap. A page that lost its amounts is one too, unless it is the only one.
    for problem in (web.nzfetch.FetchError("timed out"), web.nzfetch.Blocked("HTTP 403"), "<html><body>"):
        site = Site(PAGES, lambda address, body, problem=problem: problem if address == cli.PAGES["income-test"][0] else body)
        data = run(cli, ["amounts"], site)
        assert data["meta"]["skipped"][0]["record"] == "income-test" and "Partial" in data["meta"]["warnings"][0] and len(data["results"]) == 9
    assert "no dollar amount was found on: income-test" in run(cli, ["amounts"], swap("income-test", "$", "NZD "))["meta"]["warnings"][-1]
    run(cli, ["amounts", "income-test"], swap("income-test", "$", "NZD "), 6)
    run(cli, ["read", "income-test"], Site({**PAGES, cli.PAGES["income-test"][0]: PAGES[cli.PAGES["hearing-aids"][0]]}), 6)
    run(cli, ["read", "income-test"], swap("income-test", 'datetime="2024', 'datetime="year'), 6)
    data = run(cli, ["read", "income-test"], swap("income-test", "msd_published", "other"))
    assert "latest_data" not in data["meta"] and "No update date" in data["meta"]["warnings"][0]

    for bad in ([], ["read"], ["read", "wheelchairs"], ["amounts", "wheelchairs"], ["read", "income-test", "a"]):
        run(cli, bad, Site(PAGES), 2)
    for command in (["amounts"], ["read", "hearing-aids"]):
        failures(cli, command, PAGES, "<main>")


def regression():
    data = run(cli, ["amounts", "hearing-aids"], swap("hearing-aids", "$511.11", "a subsidy"))
    assert any("Partial" in note and "subsidy" in note for note in data["meta"]["warnings"])
    data = run(cli, ["amounts", "hearing-aids"], swap("hearing-aids", "$511.11", "$511.5"))
    assert figures(data)[0] == ("hearing-aids", "$511.5", "including")
    data = run(cli, ["amounts", "home-modifications"], swap("home-modifications", "$200", "$200,"))
    assert figures(data)[0][1] == "$200"


if __name__ == "__main__":
    regression()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("source_behaviour")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
