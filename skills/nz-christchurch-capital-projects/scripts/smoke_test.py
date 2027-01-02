#!/usr/bin/env python3
"""Saved projects first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    data, _ = ask(cli, ["--project", "63666"])
    row = data["results"][0]
    assert row["title"] == "Ōtakaro Avon River Corridor Red Zone Asset Renewals (OARC)" and row["phase"] == "(Execute) Handover"
    assert (row["budget_band"], row["estimated_start"], row["estimated_finish"]) == ("$500K to $2m", "2022-03-01", "2028-06-30")
    assert "latest_data" not in data["meta"] and "no edit date" in data["meta"]["notes"][0]
    plain = ask(cli, ["--project", "87771"])[0]["results"][0]
    assert plain["description"] is None and plain["phase"] == "N/A" and plain["estimated_start"] is None


def register(data):
    assert data["meta"]["total_matching"] > 1500 and {"Closed", "Concept"} <= set(data["meta"]["by_phase"])
    assert sum(data["meta"]["by_phase"].values()) == data["meta"]["total_matching"]


def cycleways(data):
    assert data["results"] and all("cycleway" in f"{r['title']} {r['description']}".lower() for r in data["results"])


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("whole register", ["--limit", "1"], register),
                                           ("open cycleway projects", ["--search", "cycleway", "--hide-closed"], cycleways))))
