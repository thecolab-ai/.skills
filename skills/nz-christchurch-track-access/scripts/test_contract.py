#!/usr/bin/env python3
"""Offline checks of the track status lookup."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def main() -> int:
    reader_checks()
    filtered, _ = ask(cli, ["--name", "rapaki", "--not-open"])
    assert "filters" in filtered["meta"]["no_match"]
    fixtures()
    common_checks(cli, [], URL, required="RouteServiceStatus")

    rows = ask(cli, [])[0]["results"]
    assert {r["published_status"] for r in rows[:2]} == {"Partially open", "Closed"} and rows[2]["published_status"] == "Open"
    bridle = next(r for r in rows if r["route_id"] == 277)  # the source sends this one without a line
    assert bridle["name"] == "Bridle Path" and bridle["source_errors"] == {"location": "unusable coordinates"}
    shapes, _ = ask(cli, ["--format", "geojson"])
    assert [f["geometry"] for f in shapes["features"] if f["properties"]["route_id"] == 277] == [None]

    assert {r["route_id"] for r in ask(cli, ["--name", "rapaki"])[0]["results"]} == {121, 134}
    assert [r["route_id"] for r in ask(cli, ["--name", "rāpaki", "--activity", "mountain-bike"])[0]["results"]] == [121]
    shut = ask(cli, ["--not-open"])[0]["results"]
    assert {r["route_id"] for r in shut} == {115, 335, 182, 183}
    none, _ = ask(cli, ["--name", "Zebra"])
    assert none["results"] == [] and none["meta"]["complete"] and "does not show" in none["meta"]["no_match"]
    assert ask(cli, ["--area", "peninsula"])[0]["meta"]["areas_matched"] == ["Banks Peninsula"]
    for bad in (["--area", "Fiordland"], ["--name", "?!"], ["--name", ""], ["--activity", "horse"]):
        ask(cli, bad, 2)

    # A record that does not say who it is for is not silently dropped from a walking answer.
    def unlabelled(layers):
        layers[URL]["features"][0]["attributes"]["RouteTraffic"] = None
    data, _ = ask(cli, ["--activity", "walk"], change=unlabelled)
    assert data["meta"]["partial"] and data["meta"]["left_out_no_activity"] == 1 and "1 matching record" in data["meta"]["warnings"][0]
    def no_area(layers):
        layers[URL]["features"][0]["attributes"]["RouteArea"] = None
    data, _ = ask(cli, ["--area", "Port Hills"], change=no_area)
    assert data["meta"]["partial"] and data["meta"]["left_out_no_area"] == 1
    assert "for track closures" not in str(cli.CLOSURE.findall("Please check the website for track closures"))
    shown = text(cli, ["--name", "okuti"])
    assert "Okuti Track (Walk): Partially open" in shown and "Okuti Track (Mountain Bike): Closed" in shown
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
