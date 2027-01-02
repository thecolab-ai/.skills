#!/usr/bin/env python3
"""Offline checks of approval rules, tiers, words, policy documents, partial answers and failures."""
import json
from pathlib import Path

import cli
from fake_web import Site, failures, fixture, run
import web

from contract_test import audit_skill

ADDRESS = {name: address for group in (cli.FUNDING, cli.TIERS, cli.QUESTIONS, cli.CHOICE, cli.POLICIES) for name, (address, _) in group.items()}
FILES = {"choice-in-community-living": "choice"}
PAGES = {address: fixture(f"{FILES.get(name, name)}.html") for name, address in ADDRESS.items()}


def swap(name, old, new):
    address = ADDRESS[name]
    assert old in PAGES[address], old
    return Site({**PAGES, address: PAGES[address].replace(old, new)})


def without(name, problem):
    return Site(PAGES, lambda address, body: problem if address == ADDRESS[name] else body)


def checks():
    data = run(cli, ["approval"], Site(PAGES))
    rows = {row["heading"]: row for row in data["results"]}
    assert len(rows) == data["meta"]["total"] == 13 and not data["meta"]["warnings"]
    assert "  - For people who get Carer Support the limit is $1,500." in rows["Prior approval"]["text"]
    assert rows["Overseas travel"]["under"] == ["Prior approval"] and rows["Overseas travel"]["page_updated"] == "2026-10-08"
    assert "the Purchasing Rules still apply" in data["results"][-1]["text"][0]
    assert data["meta"]["latest_data"] == "2026-12-22" and data["meta"]["oldest_page"] == "2026-10-08"

    data = run(cli, ["tier"], Site(PAGES))
    assert [(row["tier"], row["level"]) for row in data["results"]] == [("1", "Very low"), ("2", "Low"), ("3", "Medium"), ("4", "High")]
    assert ["$1,500" in row["disabled_person"] for row in data["results"]] == [True, True, True, False] and "$500" in data["results"][3]["disabled_person"]
    assert [row["host"].split(" and ")[0].rstrip(".") for row in data["results"]] == [
        "Checks in at least annually", "Checks in at least every 6 months", "Checks in at least every 3 months", "Checks in at least monthly"]
    data = run(cli, ["tier", "4"], Site(PAGES))
    assert len(data["results"]) == 1 and "- Have a discussion with the host before making any new purchases." in data["results"][0]["responsibilities"]
    assert "It lists: 1, 2, 3, 4" in run(cli, ["tier", "5"], Site(PAGES), 2)["error"]["message"]
    data = run(cli, ["tier", "4"], swap("tiers", "Tier 4 \u2013", "Fourth tier \u2013"))
    assert "Partial" in data["meta"]["warnings"][0] and data["results"][0]["level"] == "High"
    run(cli, ["tier"], swap("tiers", "Level of host guidance", "Amount of guidance"), 6)
    run(cli, ["tier"], swap("tiers", "<strong>Host</strong>", ""), 6)

    data = run(cli, ["find", "domestic travel", "gambling"], Site(PAGES))
    assert {row["page"] for row in data["results"]} == {"funding", "tiers", "questions"} and len(data["meta"]["pages_read"]) == 3
    assert any(row["text"][0].startswith("Yes, provided it meets") for row in data["results"])
    assert len(run(cli, ["find", "Very low"], Site(PAGES))["results"]) == 2  # the table counts too
    data = run(cli, ["find", "zebra"], Site(PAGES))
    assert data["results"] == [] and data["meta"]["total"] == 0 and "does not mean" in data["meta"]["warnings"][0]

    data = run(cli, ["choice"], Site(PAGES))
    assert data["meta"]["latest_data"] == "2026-04-09" and "only apply to people receiving Choice in Community Living" in data["results"][0]["text"][0]
    assert len([row for row in data["results"] if row["heading"].startswith("Rule ")]) == 4
    data = run(cli, ["policies", "hosted flexible funding arrangements"], Site(PAGES))
    links = [item["url"] for row in data["results"] for item in row.get("documents", [])]
    assert any(link.endswith("/assets/Management-of-Hosted-Flexible-Funding-Arrangements-Version-2.pdf") for link in links)
    data = run(cli, ["policies"], Site(PAGES))
    assert sum(len(row.get("documents", [])) for row in data["results"]) == 24

    # One page down is a named gap. All of them down is a failure.
    for problem in (web.nzfetch.FetchError("timed out"), web.nzfetch.Blocked("HTTP 403"), "<html><body>"):
        data = run(cli, ["approval"], without("questions", problem))
        assert data["meta"]["skipped"][0]["record"] == "questions" and "Partial" in data["meta"]["warnings"][0] and len(data["results"]) == 6
        run(cli, ["policies"], without("policies", problem), 6 if isinstance(problem, str) else 4 if "403" in str(problem) else 5)
    data = run(cli, ["approval"], swap("questions", "Prior approval and making claims", "Claims"))
    assert "Partial" in data["meta"]["warnings"][0] and len(data["results"]) == 7 and data["results"][-1]["heading"].startswith("Do the Purchasing Rules")
    data = run(cli, ["choice"], swap("choice-in-community-living", "msd_published", "other"))
    assert "latest_data" not in data["meta"] and "No update date" in data["meta"]["warnings"][0]
    run(cli, ["choice"], Site({**PAGES, ADDRESS["choice-in-community-living"]: PAGES[ADDRESS["tiers"]]}), 6)

    for bad in ([], ["find"], ["find", "a"], ["tier", ""], ["choice", "!"], ["approval", "x"]):
        run(cli, bad, Site(PAGES), 2)
    for command in (["approval"], ["tier"], ["find", "budget"]):
        failures(cli, command, PAGES, "<main>")


def regression():
    data = run(cli, ["approval"], swap("questions", "before 1 April 2026", "under the old rules"))
    assert any("Partial" in note and "1 April 2026" in note for note in data["meta"]["warnings"])
    for old, new in (("<td>4</td>", "<td>3</td>"), ("<td>High</td>", "<td></td>")):
        run(cli, ["tier"], swap("tiers", old, new), 6)
    body = PAGES[ADDRESS["tiers"]]
    start = body.rindex("<tr", 0, body.index("<td>4</td>"))
    end = body.index("</tr>", start) + len("</tr>")
    run(cli, ["tier", "4"], swap("tiers", body[start:end], ""), 6)


if __name__ == "__main__":
    regression()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("source_behaviour")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
