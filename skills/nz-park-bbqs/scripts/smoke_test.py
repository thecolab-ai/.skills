#!/usr/bin/env python3
"""Saved barbecues and tables first, then one bounded live question to each council."""
import cli
from fixture_server import ask, smoke

CCC, QT = ["--council", "christchurch"], ["--council", "queenstown-lakes"]


def fixtures():
    avon = ask(cli, [*CCC, "--park", "Avon Park"])[0]["results"]
    assert [(r["record_id"], r["fuel"], r["coin_operated"], r["shelter"], r["surveyed"], r["picnic_tables_in_park"]) for r in avon] == [
        (310735, "Gas", "No", "No", "2026-04-14", 4), (310736, "Gas", "No", "No", "2026-04-14", 4)]
    omer = ask(cli, [*QT, "--park", "St Omer"])[0]["results"]
    assert [(r["fuel"], r["burners"], r["service_status"], r["operating_status"], r["picnic_tables_in_park"]) for r in omer] == [
        ("Electric", 1, "In Use", "On", 4), ("Electric", 2, "In Use", "On", 4)]
    assert list(avon[0]) == list(omer[0]) and omer[0]["last_edited"] == "2026-12-30T00:03:59+13:00"


def live(least):
    def check(data):
        assert data["meta"]["total_matching"] >= least and not data["meta"]["partial"], data["meta"]["warnings"]
        assert all(r["park"] and r["picnic_tables_in_park"] is not None for r in data["results"]) and any(r["fuel"] for r in data["results"])
    return check


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("Christchurch barbecues", CCC, live(20)), ("Queenstown Lakes barbecues", QT, live(12)))))
