#!/usr/bin/env python3
"""Saved fields and courts first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    data, _ = ask(cli, ["--park", "Warren Park", "--sport", "softball"])
    first, second = data["results"]
    assert (first["name"], first["record_id"], first["kind"], first["surface"], first["season"]) == ("Senior Softball 1", 1915, "field", "Grass", "Summer")
    assert first["season_start"] == "2022-10-01" and second["number"] == 2 and data["meta"]["latest_data"]
    ball = ask(cli, ["--sport", "pickleball"])[0]["results"]
    assert [(r["kind"], r["park"], r["surface"]) for r in ball] == [("court", "Centennial Park", "Ashphalt")]


def netball(data):
    assert data["meta"]["total_matching"] > 30 and all(r["sport"] == "Netball" and r["service_status"] == "In Service" for r in data["results"])


def hagley(data):
    assert data["meta"]["total_matching"] > 20 and all("hagley" in r["park"].lower() for r in data["results"]) and data["meta"]["by_sport"]


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("netball courts", ["--sport", "netball"], netball), ("Hagley Park", ["--park", "hagley"], hagley))))
