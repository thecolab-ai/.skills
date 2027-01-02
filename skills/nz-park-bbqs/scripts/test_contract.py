#!/usr/bin/env python3
"""Offline checks of the barbecue and picnic table search."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import CCC, QT, fixtures

URL = {k: layer.url for k, layer in cli.LAYERS.items()}


def ids(arguments, **service):
    return [r["record_id"] for r in ask(cli, arguments, **service)[0]["results"]]


def edit(council, show, index=0, **values):
    def change(layers):
        layers[URL[council, show]]["features"][index]["attributes"].update(values)
    return change


def incomplete_tables():
    data, _ = ask(cli, [*QT, "--park", "Benmore"], change=edit("queenstown-lakes", "table", index=4, ASSTAT=None))
    assert data["meta"]["partial"]
    assert data["results"][0]["picnic_tables_in_park"] is None


def unknown_status():
    data, _ = ask(cli, [*QT, "--park", "Benmore"], change=edit("queenstown-lakes", "table", index=4, OPSTAT="99"))
    assert data["meta"]["partial"] and data["results"][0]["picnic_tables_in_park"] is None


def main() -> int:
    incomplete_tables()
    unknown_status()
    reader_checks()
    fixtures()
    common_checks(cli, [*CCC, "--show", "table"], URL["christchurch", "table"], required="ServiceStatus")
    common_checks(cli, [*QT, "--show", "table"], URL["queenstown-lakes", "table"], required="ASSTAT", spatial=False)

    # Fuel is asked in plain words and answered as published. A barbecue of unrecorded fuel is counted.
    gas, _ = ask(cli, [*CCC, "--fuel", "gas"])
    assert {r["fuel"] for r in gas["results"]} == {"Gas"} and gas["meta"]["fuel_not_recorded"] == 2
    assert ids([*QT, "--fuel", "wood"]) == [1] and ask(cli, [*QT, "--fuel", "electric"])[0]["meta"]["fuel_not_recorded"] == 1
    none, _ = ask(cli, [*CCC, "--fuel", "wood"])
    assert none["results"] == [] and none["meta"]["complete"] and none["meta"]["no_match"]

    # A park with tables and no barbecue is known. A park in neither list is an error that claims nothing.
    known, _ = ask(cli, [*CCC, "--park", "barrington"])
    assert known["results"] == [] and known["meta"]["parks_matched"] == ["Barrington Park"]
    wrong = ask(cli, [*CCC, "--park", "Avon Reserve"], 2)[0]["error"]["message"]
    assert "does not show that there is none" in wrong and "Avon Park" in wrong

    # Queenstown Lakes codes: an unknown one is null and named. Disused or switched off is hidden but counted.
    odd = next(r for r in ask(cli, QT, change=edit("queenstown-lakes", "bbq", FUEL="09"))[0]["results"] if r["record_id"] == 1)
    assert odd["fuel"] is None and odd["source_errors"] == {"fuel": "09"}
    for change in ({"ASSTAT": "01"}, {"OPSTAT": "02"}):
        hidden, _ = ask(cli, QT, change=edit("queenstown-lakes", "bbq", **change))
        assert 1 not in {r["record_id"] for r in hidden["results"]} and hidden["meta"]["out_of_service_hidden"] == 1
        assert 1 in ids([*QT, "--include-out-of-service"], change=edit("queenstown-lakes", "bbq", **change))
    assert ask(cli, [*QT, "--park", "Benmore"], change=edit("queenstown-lakes", "table", index=4, ASSTAT="03"))[0]["results"][0]["picnic_tables_in_park"] == 2
    # The furniture layer also holds seats, so each question to it asks for picnic tables.
    _, server = ask(cli, [*QT, "--show", "table"])
    assert all("SUBTYPE = 1" in a["where"] for a in server.asked if "IdsOnly" in str(a) or a.get("orderByFields") == "objectid")

    # Without the table list the barbecues still stand, marked partial, with no count rather than zero.
    def broken(layers):
        for feature in layers[URL["christchurch", "table"]]["features"]:
            feature["attributes"].pop("ServiceStatus")
    part, _ = ask(cli, CCC, change=broken)
    assert part["results"] and part["meta"]["partial"] and part["results"][0]["picnic_tables_in_park"] is None
    assert "could not be read" in part["meta"]["warnings"][0]

    for bad in ([], ["--council", "auckland"], [*QT, "--address", "1 Lake Esplanade"], [*CCC, "--show", "table", "--fuel", "gas"], [*CCC, "--fuel", "coal"],
                [*CCC, "--park", ""], [*QT, "--lat", "-43.5", "--lon", "172.6"], [*CCC, "--lat", "-45.03", "--lon", "168.65"]):
        ask(cli, bad, 2)
    assert "Avon Park: Gas barbecue, In Service" in text(cli, CCC) and "Park not recorded: picnic table" in text(cli, [*CCC, "--show", "table"])
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
