#!/usr/bin/env python3
"""Offline checks of the drainage lookup against trimmed real replies."""
from pathlib import Path

import checks
import cli
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]
ALL = ("schemes", "ratings", "drains")


def by_name(values: dict, where: str) -> bool:
    return "= '" not in where or f"= '{values.get('SUBDIVISION') or values.get('DISTRICT_NAME')}'" in where


def list_limit():
    code, data = ask(cli.main, ["--list", "--limit", "1", "--json"], Source(load("schemes")))
    assert code == 0 and len(data["results"]) == 1 and data["meta"]["partial"]
    assert "Raise --limit" in " ".join(data["meta"]["notes"])


def no_number():
    layers = load(*ALL)
    fields = layers[cli.DRAINS.url]["metadata"]["fields"]
    fields[:] = [f for f in fields if f["name"] != "DRAIN_NUMBER"]
    source = Source(layers)
    code, data = ask(cli.main, ["--at", "-37.5174,175.0975", "--json"], source)
    assert code == 0 and not any("DRAIN_NUMBER" in q.get("orderByFields", "") for q in source.asked)


def drainage() -> None:
    source = Source(load(*ALL))
    code, data = ask(cli.main, ["--at", "-37.5174,175.0975", "--radius-m", "300", "--json"], source)
    rows = data["results"]
    assert code == 0 and {r["source"] for r in rows} == {"scheme", "rating-class", "drain"}
    assert [q.get("distance") for q in source.asked if q.get("resultOffset") == 0] == [None, None, 300], "only drains use the radius"
    drains = {r["asset_id"]: r for r in rows if r["source"] == "drain"}
    assert drains[78563]["length_m"] == 959 and drains[78563]["purpose"] is None and drains[74708]["drain_number"] == 1
    assert drains[39771]["drain_number"] is None and drains[39771]["remark"] == "Not currently administered by council"
    assert drains[39771]["district"] == "Manor Park SRA" and drains[74708]["remark"] is None
    assert "name removed" not in str(data), "drain descriptions can hold landowner names"
    ratings = {r["rate_type"]: r for r in rows if r["source"] == "rating-class"}
    assert ratings["348B"]["rating_class"] == "B" and ratings["348B"]["rating_note"] is None and ratings["321G"]["rating_note"] == "not rated"

    empty = load(*ALL)
    for layer in empty.values():
        layer["features"] = []
    code, data = ask(cli.main, ["--at", "-36.85,174.76", "--json"], Source(empty))
    notes = " ".join(data["meta"]["notes"])
    assert code == 0 and all(t in notes for t in ("not in a mapped council drainage", "No drainage rating class", "within 200 m"))

    code, data = ask(cli.main, ["--district", "pukekapia 1", "--json"], Source(load(*ALL), by_name))
    assert code == 0 and [r["source"] for r in data["results"]] == ["scheme", "drain", "drain"] and data["meta"]["district"] == "Pukekapia 1"
    code, data = ask(cli.main, ["--district", "Pukekapia 2", "--json"], Source(load(*ALL), by_name))
    assert code == 0 and len(data["results"]) == 1 and "no drains under this district" in data["meta"]["notes"][0]

    layers = load(*ALL)
    layers[cli.DRAINS.url]["features"][1]["attributes"]["LENGTH_M"] = 0
    code, data = ask(cli.main, ["--at", "-37.5174,175.0975", "--json"], Source(layers))
    zero = [r for r in data["results"] if r.get("asset_id") == 74708][0]
    assert code == 0 and zero["length_m"] is None and zero["issues"] == ["published length is 0"]
    for argv in ([], ["--district", "Atlantis"], ["--district", "Pukekapia"], ["--district", ""], ["--list", "--radius-m", "5"],
                 ["--at", "-37.5,175.1", "--radius-m", "0"], ["--at", "-37.5,175.1", "--list"]):
        assert ask(cli.main, [*argv, "--json"], Source(load(*ALL), by_name))[0] == 2, argv


if __name__ == "__main__":
    list_limit()
    no_number()
    checks.everywhere()
    checks.standard(cli.main, ["--at", "-37.5174,175.0975"], list(ALL), target="drains", paged=False, geojson=False)
    checks.standard(cli.main, ["--list"], ["schemes"], paged=False, geojson=False, stale=False)
    drainage()
    raise SystemExit(contract_test.run_contract_test(SKILL))
