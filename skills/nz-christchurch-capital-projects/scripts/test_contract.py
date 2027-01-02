#!/usr/bin/env python3
"""Offline checks of the capital project search."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def projects(arguments, **service):
    return [r["project"] for r in ask(cli, arguments, **service)[0]["results"]]


def main() -> int:
    reader_checks()
    hidden, _ = ask(cli, ["--project", "1364", "--hide-closed"])
    assert "filters" in hidden["meta"]["no_match"]
    fixtures()
    common_checks(cli, [], URL, required="DisplayPhase")

    # Words match in any order, without macrons, and a title match comes before one in the description.
    assert projects(["--search", "zone otakaro"]) == [63666] and projects(["--search", "scruttons heathcote"]) == [76344]
    assert projects(["--search", "te kaha"])[0] == 1026
    none, _ = ask(cli, ["--search", "monorail"])
    assert none["results"] == [] and none["meta"]["complete"] and "no such project" in none["meta"]["no_match"]
    assert ask(cli, ["--project", "5"])[0]["results"] == []

    # Close and Closed stay apart, and both sort after live work.
    assert projects(["--phase", "closed"]) == [1364, 47030] and 1364 not in projects(["--phase", "close"])
    assert projects(["--phase", "construction"]) == [81901, 76344]
    _, server = ask(cli, ["--phase", "closed", "--project", "1364"])
    assert server.asked[-1]["where"] == "Project = 1364 AND DisplayPhase IN ('Closed')"
    live = projects(["--hide-closed", "--limit", "50"])
    assert 1026 not in live and 1364 not in live and {63666, 86116, 41686} <= set(live)
    assert projects([])[:len(live)] == live
    counted, _ = ask(cli, [])
    assert counted["meta"]["by_phase"]["Close"] == 7 and sum(counted["meta"]["by_phase"].values()) == counted["meta"]["total_matching"]

    # Two spellings of one activity are both found.
    transport, _ = ask(cli, ["--activity", "transport"])
    assert transport["meta"]["activities_matched"] == ["Transport", "Transportation"]
    assert ask(cli, ["--activity", "parks, heritage & coastal"])[0]["meta"]["activities_matched"] == ["Parks, Heritage and Coastal Environment"]

    def nameless(layers):
        layers[URL]["features"][0]["attributes"]["Activity"] = " "
    assert ask(cli, ["--activity", "transport"], change=nameless)[0]["meta"]["partial"]

    def overdue(layers):
        row = next(f["attributes"] for f in layers[URL]["features"] if f["attributes"]["Project"] == 76344)
        row["EstimatedFinish"] = 1751198400000
    late = ask(cli, ["--project", "76344"], change=overdue)[0]["results"][0]
    assert late["estimated_finish"] == "2025-06-30" and "has passed" in late["estimate_passed"]
    assert "estimate_passed" not in ask(cli, ["--project", "1026"])[0]["results"][0]

    for bad in (["--activity", "Defence"], ["--activity", ""], ["--phase", "finished"], ["--phase", ""], ["--search", "  "], ["--search", ""],
                ["--project", "x"], ["--phase", "closed", "--hide-closed"]):
        ask(cli, bad, 2)
    assert "(Execute) Construction" in text(cli, ["--project", "81901"])
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
