#!/usr/bin/env python3
"""Offline checks of the bike parking lookup."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def stands(arguments, **service):
    return [r["stand_id"] for r in ask(cli, arguments, **service)[0]["results"]]


def main() -> int:
    reader_checks()
    fixtures()
    common_checks(cli, [], URL, required="Type")

    # Barriers are not parking, and a removed stand is counted but not offered.
    plain, _ = ask(cli, [])
    assert {r["type"] for r in plain["results"]} == {"Cycle Stand"} and 311518 not in stands([])
    assert plain["meta"]["other_items_here"] == {"Cycle Barrier": 4, "Cycle Repair Station": 2} and plain["meta"]["out_of_service_hidden"] == 1
    assert 311518 in stands(["--include-out-of-service"]) and 402 in stands(["--type", "all"])
    assert stands(["--type", "repair-station"]) == [312604, 312609]
    odd = ask(cli, ["--type", "repair-station"])[0]["results"][1]
    assert odd["number_of_stands"] is None and odd["source_errors"] == {"number_of_stands": "-1"}

    # A park and the pool in it are separate sites. Most stands name none, so the answer says so.
    jellie, _ = ask(cli, ["--site", "jellie"])
    assert jellie["meta"]["sites_matched"] == ["Jellie Park", "Jellie Park Rec And Sports Ctr"] and len(jellie["results"]) == 6
    assert "name no site" in jellie["meta"]["notes"][-1]
    police, _ = ask(cli, ["--site", "Police Reserve"])
    assert police["results"] == [] and police["meta"]["complete"] and police["meta"]["other_items_here"] == {"Cycle Barrier": 1}
    assert "try --address" in ask(cli, ["--site", "Atlantis"], 2)[0]["error"]["message"]

    assert stands(["--design", "locky"]) == [313452]
    assert "Locky Dock" in ask(cli, ["--design", "hoverboard"], 2)[0]["error"]["message"]
    for bad in (["--site", ""], ["--site", "?"], ["--design", ""], ["--type", "pump"], ["--lat", "-43.5", "--lon", "172.6", "--radius", "6000"]):
        ask(cli, bad, 2)
    shown = text(cli, ["--limit", "50"])
    assert "holds 46 bikes" in shown and "number of bikes not recorded" in shown
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
