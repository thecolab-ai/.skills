#!/usr/bin/env python3
"""Offline checks of the boat ramp search."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def ramps(arguments, **service):
    return {r["ramp_id"] for r in ask(cli, arguments, **service)[0]["results"]}


def check_unknown():
    bad, _ = ask(cli, ["--name", "Atlantis", "--lat", "-43.53", "--lon", "172.63"], 2, match=lambda a, f: "geometry" not in a)
    assert "Purau Bay" in bad["error"]["message"]


def main() -> int:
    check_unknown()
    reader_checks()
    fixtures()
    common_checks(cli, [], URL, required="ServiceStatus")

    # The words people use can be in the site, the description or the comment.
    assert ramps(["--name", "akaroa"]) == {139473} and ramps(["--name", "Mt Pleasant Yacht Club"]) == {86225} and ramps(["--name", "purau bay"]) == {86258}
    assert "Search by place" in ask(cli, ["--name", "akaroa"])[0]["meta"]["notes"][-1]
    wrong = ask(cli, ["--name", "Taylors Mistake"], 2)[0]["error"]["message"]
    assert "Purau Bay" in wrong and "--lat" in wrong
    away, _ = ask(cli, ["--name", "akaroa", "--lat", "-43.53", "--lon", "172.63"], match=lambda a, f: "geometry" not in a)
    assert away["results"] == [] and away["meta"]["complete"] and away["meta"]["no_match"]

    # A length of 0 is not a measurement, and a ramp without a survey date still counts.
    everything = {r["ramp_id"]: r for r in ask(cli, [])[0]["results"]}
    assert everything[311217]["length_m"] is None and everything[311217]["source_errors"] == {"length_m": "0"} and everything[311217]["width_m"] == 1.2
    assert everything[311226]["surveyed"] is None and everything[311226]["material"] == "Wood"
    assert ramps(["--material", "wood"]) == {311226} and "Rock" in ask(cli, ["--material", "steel"], 2)[0]["error"]["message"]

    council, _ = ask(cli, ["--council-owned"])
    assert 86263 not in {r["ramp_id"] for r in council["results"]} and council["meta"]["other_owners_hidden"] == 1

    def shut(layers):
        layers[URL]["features"][0]["attributes"]["ServiceStatus"] = "Out of Service"
    closed, _ = ask(cli, [], change=shut)
    assert 85186 not in {r["ramp_id"] for r in closed["results"]} and closed["meta"]["out_of_service_hidden"] == 1
    assert 85186 in ramps(["--include-out-of-service"], change=shut)

    for bad in (["--name", ""], ["--name", "?"], ["--material", ""], ["--lat", "-43.8", "--lon", "172.9", "--radius", "50001"]):
        ask(cli, bad, 2)
    shown = text(cli, [])
    assert "Lyttelton Port: concrete ramp, In Service, private" in shown and "ramp of unrecorded material" in shown and "STALE" in shown
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
