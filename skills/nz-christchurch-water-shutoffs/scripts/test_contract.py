#!/usr/bin/env python3
"""Offline checks of the water shutoff lookup."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def edit(shutoff_id, **values):
    def change(layers):
        next(f for f in layers[URL]["features"] if f["attributes"]["WaterShutOffID"] == shutoff_id)["attributes"].update(values)
    return change


def ids(arguments, **service):
    return [r["shutoff_id"] for r in ask(cli, arguments, **service)[0]["results"]]


def main() -> int:
    reader_checks()
    fixtures()
    common_checks(cli, [], URL, required="WorkStatus")

    # Soonest first, then the most recent past one. The clock in the saved test stands at 9.30 pm on 30 December 2026.
    assert ids([]) == [17297, 17403, 17504, 17500, 17443, 16931, 17068]
    running = edit(17504, PlannedFinishTime=1798621200000)  # finish moved to 10 pm
    assert ids(["--when", "now"], change=running) == [17504] and ids([], change=running)[0] == 17504
    done = edit(17297, ActualFinishTime=1798600000000)
    assert ids(["--when", "later"], change=done) == [17403]
    none, _ = ask(cli, ["--when", "now"])
    assert none["results"] == [] and none["meta"]["complete"] and "does not prove" in none["meta"]["no_match"]
    timeless, _ = ask(cli, ["--when", "later"], change=edit(17403, PlannedStartTime=None, PlannedFinishTime=None))
    assert timeless["meta"]["partial"] and "no usable times" in timeless["meta"]["warnings"][0]

    # Cancelled and withdrawn jobs are counted, shown on request and never called current.
    whole, _ = ask(cli, [])
    assert whole["meta"]["cancelled_or_withdrawn_hidden"] == 3 and whole["meta"]["by_timing"] == {"now": 0, "later": 2, "past": 5, "unknown": 0}
    assert set(ids(["--include-cancelled"])) >= {16635, 13317, 455}
    assert "Cancelled or withdrawn, Bryndwr" in text(cli, ["--id", "16635"])
    gone, _ = ask(cli, ["--id", "5"])
    assert gone["results"] == [] and "no shutoff with that ID" in gone["meta"]["no_match"]

    # Suburbs: one of several, exact, real but quiet, unknown, and a job that names none.
    assert ids(["--suburb", "shirley"]) == [17403] and ids(["--suburb", "PAPANUI"]) == [17068]
    assert ids(["--suburb", "Kaituna Valley"]) == [] and cli.suburb_names("Mount Pleasant, Styx") == {"mt pleasant", "styx"}
    hidden, _ = ask(cli, ["--suburb", "Bryndwr"])
    assert hidden["results"] == [] and hidden["meta"]["cancelled_or_withdrawn_hidden"] == 1
    assert "Kaituna Valley" in ask(cli, ["--suburb", "Atlantis"], 2)[0]["error"]["message"]
    nameless, _ = ask(cli, ["--suburb", "Shirley"], change=edit(17504, LocationSuburb=None))
    assert nameless["meta"]["partial"] and "17504" in nameless["meta"]["warnings"][0]
    for bad in (["--suburb", "Papanui, Shirley"], ["--suburb", ""], ["--id", "17504", "--suburb", "Shirley"], ["--when", "soon"],
                ["--suburb", "Shirley", "--lat", "-43.5", "--lon", "172.6"], ["--id", "x"]):
        ask(cli, bad, 2)

    # An address inside the area is 0 m away, and a list nobody has touched for days says so.
    there = ["--lat", "-43.5347", "--lon", "172.5923"]
    assert [r["distance_m"] < 100 for r in ask(cli, there)[0]["results"] if r["shutoff_id"] == 17297] == [True]
    def old(layers):
        for f in layers[URL]["features"]:
            f["attributes"]["LastEditDate"] -= 10 * 86_400_000
    assert any("STALE" in w for w in ask(cli, [], change=old)[0]["meta"]["warnings"])
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
