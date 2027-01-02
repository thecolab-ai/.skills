#!/usr/bin/env python3
"""Offline checks of the tsunami route records."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import CCC, GDC, fixtures

URL, GDC_URL = cli.COUNCILS["christchurch"].url, cli.COUNCILS["gisborne"].url


def ids(arguments, **service):
    return [r["record_id"] for r in ask(cli, arguments, **service)[0]["results"]]


def filtered():
    empty, _ = ask(cli, [*GDC, "--name", "Wainui Rd", "--type", "alternate"])
    assert not empty["results"] and "filters" in empty["meta"]["no_match"]
    assert "whole layer" in text(cli, GDC)
    assert "STALE" in text(cli, CCC)


def main() -> int:
    filtered()
    reader_checks()
    fixtures()
    common_checks(cli, CCC, URL, required="RouteDescription")
    common_checks(cli, GDC, GDC_URL, required="Type", spatial=False)

    # Short forms on either side, areas, and roads in the middle of a description
    assert ids([*CCC, "--name", "bridge street"]) == ids([*CCC, "--name", "Bridge St"]) and set(ids([*CCC, "--name", "bridge street"])) == {7, 8, 9, 10}
    assert set(ids([*CCC, "--name", "southshore"])) == {8, 9, 10} and set(ids([*CCC, "--name", "Marshlands Rd"])) == {1, 2}
    assert set(ids([*CCC, "--name", "Ferry"])) == {11, 13}
    assert ids([*GDC, "--type", "alternate"]) == [242, 243, 257] and ids([*GDC, "--name", "Wainui Rd", "--type", "foot"]) == [162]
    assert set(ids([*GDC, "--name", "Nelson Road"])) == {31, 81, 111}

    # A name search says that some lines have no name, and no match is never read as safe.
    none, _ = ask(cli, [*GDC, "--name", "Gladstone Road"])
    assert none["results"] == [] and none["meta"]["complete"] and none["meta"]["unnamed_lines"] == 3 and "safe" in none["meta"]["no_match"]
    away, _ = ask(cli, [*GDC, "--lat", "-38.68", "--lon", "178.03"], match=lambda a, f: "geometry" not in a)
    assert away["results"] == [] and "does not show that the place is safe" in away["meta"]["no_match"]
    assert all("not directions or a warning" in ask(cli, c)[0]["meta"]["notes"][0] for c in (CCC, GDC))

    # Gisborne's date comes from the layer. Without it the records stand and the age is unknown.
    def undated(layers):
        del layers[GDC_URL]["about"]["editingInfo"]
    old, _ = ask(cli, GDC, change=undated)
    assert old["results"] and "latest_data" not in old["meta"] and "age is unknown" in old["meta"]["notes"][-1]

    for bad in ([], ["--council", "napier"], [*CCC, "--type", "foot"], [*GDC, "--address", "10 Awapuni Road"], [*GDC, "--name", ""],
                [*GDC, "--lat", "-43.53", "--lon", "172.63"], [*CCC, "--lat", "-38.68", "--lon", "178.03"], [*GDC, "--type", "bus"]):
        ask(cli, bad, 2)
    assert "No road name recorded | Vehicle Route" in text(cli, GDC)
    assert ask(cli, GDC, 5, fail=cli.gis.nzfetch.FetchError("down"))[0]["meta"]["source_url"] == GDC_URL
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
