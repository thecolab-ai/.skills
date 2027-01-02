#!/usr/bin/env python3
"""Saved trees first, then one bounded live question to each council."""
import cli
from fixture_server import ask, smoke

CCC, WCC = ["--council", "christchurch"], ["--council", "wellington"]


def fixtures():
    data, _ = ask(cli, [*CCC, "--street", "whitburn ave"])
    row = data["results"][-1]
    assert (row["tree_id"], row["species"], row["common_name"], row["site"]) == (188656, "Abies alba (Silver Fir)", "Silver Fir", "Whitburn Avenue")
    assert row["last_observed"] == "2026-12-16" and row["height_m"] is None and row["record_status"] == "Defects Liability"
    assert data["meta"]["by_species"] == [{"species": "Abies alba (Silver Fir)", "trees": 6}]
    glen, _ = ask(cli, [*WCC, "--street", "Parsons Glen"])
    assert glen["meta"]["by_species"] == [{"species": "Lagunaria patersonia subsp. patersonia", "trees": 4}, {"species": "Cupressus arizonica", "trees": 1}]
    assert glen["results"][0]["suburb"] == "Karori" and glen["results"][0]["common_name"] is None and glen["results"][0]["height_m"] == 4.5
    assert list(glen["results"][0]) == list(row) and glen["meta"]["publisher"] == "Wellington City Council"


def street(name):
    def check(data):
        assert data["results"] and {r["site"] for r in data["results"]} == {name} and not data["meta"]["partial"]
        assert sum(s["trees"] for s in data["meta"]["by_species"]) == data["meta"]["total_matching"]
    return check


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("Christchurch street", [*CCC, "--street", "Whitburn Avenue"], street("Whitburn Avenue")),
                                           ("Wellington street", [*WCC, "--street", "The Terrace"], street("The Terrace")))))
