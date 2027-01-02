#!/usr/bin/env python3
"""Offline checks: matching, paging, odd records, map output and failures."""
import copy
import json
from pathlib import Path

import cli
from offline import Layer, ask, failures, run
from smoke_test import RECORDS, fixture

from contract_test import audit_skill

ALL = Layer(RECORDS)


def names(*argv, source=ALL):
    return [r["name"] for r in ask(cli, source, "search", *argv)["results"]]


def searches():
    assert names("pita pit") == names("PITAPIT") == ["PitaPit Blenheim"]
    assert names("raupo cafes and restaurants") == names("Raupō Café") == ["Raupo Cafe & Restaurant"]
    assert names("brumbys") == ["Brumby's Bakery"] and names("rumby") == ["Brumby's Bakery"]
    assert names("bakery", "--address", "cleghorn") == ["Redwood Bakery"]
    assert names("--programme", "np1") == ["Quay Connect"] and names("--programme", "np2") == ["Omaka Marae Incorporated"]
    assert names("camp") == names("waves") == []
    none = ask(cli, ALL, "search", "o'malley%' OR 1=1")
    assert none["results"] == [] and not none["meta"]["partial"] and "does not mean unregistered" in none["meta"]["warnings"][-1]
    code, out, _ = run(cli, ALL, "search", "o'malley")
    assert code == 0 and "0 of 11 food records match" in out
    trader, = ask(cli, ALL, "search", "kai-tere")["results"]
    assert trader["address"] == "Seymour Street Blenheim" and "map position" in trader["address_note"] and trader["lon"] > 174
    cut = ask(cli, ALL, "search", "--limit", "2")["meta"]
    assert cut["truncated"] and cut["partial"] and cut["matched"] == 11
    counts = ask(cli, ALL, "programmes")
    assert {r["registration"]: r["records"] for r in counts["results"]} == {
        "Food Control Plan": 8, "National Programme Level 1": 1, "National Programme Level 2": 1, "National Programme Level 3": 1}
    for argv in (["!!"], [""], ["x", "--address", "-"], ["--programme", "np4"], ["--limit", "0"], ["--bbox", "1,2,3"], ["--region", "x"]):
        ask(cli, ALL, "search", *argv, code=2)


def maps():
    box = ("--bbox", "173.99,-41.31,174.05,-41.26")
    assert names(*box) == ["Cancun Eats", "Kai-Tere Aotearoa", "Subway Picton"]
    shapes = ask(cli, ALL, "search", *box, "--format", "geojson")
    assert shapes["type"] == "FeatureCollection" and len(shapes["features"]) == 3 and shapes["meta"]["licence"] == "CC BY 4.0"
    lon, lat = shapes["features"][-1]["geometry"]["coordinates"]
    assert 173.99 < lon < 174.05 and -41.31 < lat < -41.26


def odd_records():
    ask(cli, lambda url: {**ALL(url), "success": False}, "search", code=6)
    ask(cli, lambda url: {**ALL(url), "exceededTransferLimit": True}, "search", code=6)
    paged = Layer(RECORDS, page=5)
    assert len(names(source=paged)) == 11 and [a.get("resultOffset") for a in paged.asked] == [None, "0", "5", "10"]
    missing = copy.deepcopy(RECORDS)
    first = next(f for f in missing if f["attributes"]["Name"] == "PitaPit Blenheim")
    missing.insert(0, missing.pop(missing.index(first)))
    del first["attributes"]["Address"]
    first["geometry"] = ["not a point"]
    one = ask(cli, Layer(missing, page=1), "search", "PitaPit")
    assert one["results"][0]["address"] is None and one["meta"]["without_position"] == ["PitaPit Blenheim"]
    odd = copy.deepcopy(RECORDS)
    by_name = {f["attributes"]["Name"]: f for f in odd}
    by_name["Subway Picton"]["geometry"] = None
    by_name["Nutt Ranch"]["geometry"] = {"x": "NaN", "y": "NaN"}
    by_name["Quay Connect"]["attributes"]["Description"] = None
    data = ask(cli, Layer(odd), "search")
    assert len(data["results"]) == 11 and data["meta"]["partial"]
    assert data["meta"]["without_position"] == ["Nutt Ranch", "Subway Picton"] and data["meta"]["incomplete"] == ["Quay Connect"]
    assert ask(cli, Layer(odd), "search", "subway", "--format", "geojson")["features"][0]["geometry"] is None

    def short(url):
        reply = ALL(url)
        return {**reply, "count": 99} if "count" in reply else {**reply, "features": reply["features"] if "resultOffset=0" in url else []}
    ask(cli, short, "search", code=6)
    ask(cli, lambda url: ALL(url) if "returnCountOnly" in url else {**ALL(url), "features": [RECORDS[0]] * 5}, "search", code=6)
    ask(cli, Layer([]), "search", code=6)
    renamed = [{**f, "attributes": {("Trade" if k == "Name" else k): v for k, v in f["attributes"].items()}} for f in RECORDS]
    ask(cli, Layer(renamed), "search", code=6)
    for number, code in ((400, 6), (499, 4), (500, 5)):
        ask(cli, lambda url: {"error": {"code": number, "message": "x"}}, "search", code=code)
    failures(cli, "search", "bakery", empty=4)  # the shared fetcher reads an empty JSON reply as a block
    failures(cli, "programmes", empty=4)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    searches()
    maps()
    odd_records()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
