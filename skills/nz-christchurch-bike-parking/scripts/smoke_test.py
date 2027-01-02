#!/usr/bin/env python3
"""Saved stands first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    rows = {r["stand_id"]: r for r in ask(cli, ["--type", "all", "--include-out-of-service"])[0]["results"]}
    dock = rows[313452]
    assert (dock["design"], dock["bikes"], dock["owner"], dock["site"]) == ("Locky Dock", 10, "Private", None)
    assert dock["surveyed"] == "2025-06-06" and rows[311447]["site"] == "Jellie Park Rec And Sports Ctr"
    assert rows[311518]["service_status"] == "Removed" and rows[44593]["bikes"] is None and rows[402]["type"] == "Cycle Barrier"


def centre(data):
    rows = data["results"]
    assert data["meta"]["total_matching"] > 50 and all(r["distance_m"] <= 301 for r in rows)
    assert [r["distance_m"] for r in rows] == sorted(r["distance_m"] for r in rows)


def everything(data):
    assert data["meta"]["total_matching"] > 1500 and not data["meta"]["partial"], data["meta"]["warnings"]


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("near Cathedral Square", ["--lat", "-43.5309", "--lon", "172.6366"], centre),
                                           ("all stands", ["--limit", "1"], everything))))
