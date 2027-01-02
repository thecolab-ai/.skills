#!/usr/bin/env python3
"""Saved tracks first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    data, _ = ask(cli, ["--name", "okuti"])
    bike, walk = sorted(data["results"], key=lambda r: r["activity"])
    assert (bike["route_id"], bike["activity"], bike["published_status"]) == (335, "Mountain Bike", "Closed")
    assert (walk["route_id"], walk["activity"], walk["published_status"]) == (115, "Walk", "Partially open")
    assert "first 1.1km" in walk["warning"] and bike["warning"] == "Track closed due to storm damage."
    assert walk["last_edited"] == "2026-11-09T10:43:28+13:00" and walk["length"] == "7 km"
    lambing = ask(cli, ["--name", "Isaac Loop"])[0]["results"][0]
    assert lambing["published_status"] == "Open" and "warning mentions a closure" in lambing["closure_mentioned"]


def everything(data):
    assert data["meta"]["total_matching"] > 300 and not data["meta"]["partial"], data["meta"]["warnings"]
    assert all(r["published_status"] for r in data["results"])


def rapaki(data):
    assert {"Walk", "Mountain Bike"} <= {r["activity"] for r in data["results"]}


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("all tracks", ["--limit", "200"], everything),
                                           ("Rapaki without its macron", ["--name", "Rapaki"], rapaki))))
