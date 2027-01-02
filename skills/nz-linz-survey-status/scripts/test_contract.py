#!/usr/bin/env python3
"""Offline checks of the LINZ survey lookup against trimmed real replies."""
from pathlib import Path

import checks
import cli
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]
ALL = ("contracts", "published", "lidar")


def surveys() -> None:
    source = Source(load(*ALL))
    code, data = ask(cli.main, ["--at", "-41.51,173.96", "--json"], source)
    assert code == 0 and {r["source"] for r in data["results"]} == {"imagery-projects", "published-imagery", "lidar"}
    assert all(q["geometry"] == "173.96,-41.51" for q in source.asked if "where" in q)
    by_name = {r["name"]: r for r in data["results"]}
    project = by_name["Marlborough"]
    assert project["survey_status"] == "In progress" and project["expected_release"] == "Q3 2027"
    assert project["ground_sample_distance_m"] is None and project["record_updated"].startswith("2026-10-29T06:00:43+13:00")
    photos = by_name["Marlborough 0.4m Rural Aerial Photos (2008)"]
    assert photos["flown_to"] == "2008-02-21" and photos["view"] is None and "data.linz.govt.nz/layer/" in photos["download"]
    coming = by_name["Marlborough LiDAR (2026)"]
    assert coming["survey_status"] == "In Progress" and coming["expected_release"] == "Q1 (2027)" and coming["flown_from"] is None

    code, data = ask(cli.main, ["--name", "tasm", "--json"], Source(load(*ALL)))
    assert code == 0 and [r["name"] for r in data["results"]] == ["Tasman"] and data["meta"]["partial"] is False
    assert "Nothing listed" in data["meta"]["notes"][0] and "LiDAR" in data["meta"]["notes"][0]
    code, data = ask(cli.main, ["--name", "marlborough", "--limit", "1", "--json"], Source(load(*ALL)))
    assert data["meta"]["partial"] is True and "Raise --limit" in " ".join(data["meta"]["notes"])

    layers = load("published")
    layers[cli.PUBLISHED.url]["features"][0]["attributes"]["flown_to"] = "summer 2008"
    code, data = ask(cli.main, ["--name", "marlborough", "--kind", "imagery", "--json"], Source(layers))
    assert code == 0 and any("not a plain date" in " ".join(r.get("issues", [])) for r in data["results"])
    for argv in ([], ["--name", "%"], ["--name", ""], ["--at", "-41.5,173.9", "--name", "x"], ["--name", "x", "--kind", "radar"]):
        assert ask(cli.main, [*argv, "--json"], Source(load(*ALL)))[0] == 2, argv


if __name__ == "__main__":
    checks.everywhere()
    checks.standard(cli.main, ["--name", "marlborough"], list(ALL), target="published", paged=False, geojson=False)
    checks.standard(cli.main, ["--at", "-41.51,173.96", "--kind", "lidar"], ["lidar"], paged=False, geojson=False, stale=False)
    surveys()
    raise SystemExit(contract_test.run_contract_test(SKILL))
