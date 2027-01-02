#!/usr/bin/env python3
"""Saved route records first, then one bounded live question to each council."""
import cli
from fixture_server import ask, smoke

CCC, GDC = ["--council", "christchurch"], ["--council", "gisborne"]


def fixtures():
    sumner = ask(cli, [*CCC, "--name", "Sumner"])[0]
    assert len(sumner["results"]) == 1 and sumner["results"][0]["roads"] == "Wakefield Avenue - Evans Pass Road - Summit Road"
    assert sumner["results"][0]["last_edited"].startswith("2020-12-04T") and "STALE" in sumner["meta"]["warnings"][0]
    awapuni = ask(cli, [*GDC, "--name", "Awapuni Road"])[0]
    assert [(r["record_id"], r["route_type"]) for r in awapuni["results"]] == [(1, "Vehicle Route"), (2, "Vehicle Route"), (78, "Vehicle Route")]
    assert awapuni["meta"]["latest_data"] == "2026-09-02T09:57:09+12:00" and awapuni["meta"]["publisher"] == "Gisborne District Council"
    assert list(awapuni["results"][0]) == list(sumner["results"][0])


def christchurch(data):
    assert data["meta"]["total_matching"] >= 10 and all(r["area"] and r["roads"] for r in data["results"])


def gisborne(data):
    assert data["meta"]["total_matching"] > 100 and {r["route_type"] for r in data["results"]} <= {"Vehicle Route", "Foot Route", "Alternate Route"}
    assert data["meta"]["latest_data"]


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("Christchurch routes", CCC, christchurch), ("Gisborne routes", [*GDC, "--limit", "200"], gisborne))))
