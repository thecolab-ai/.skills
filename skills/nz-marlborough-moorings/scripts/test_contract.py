#!/usr/bin/env python3
"""Offline checks: identifiers, statuses, odd values, paging, map output and failures."""
import copy
import json
from pathlib import Path

import cli
from offline import Layer, ask, failures, run
from smoke_test import RECORDS, fixture

from contract_test import audit_skill

ALL = Layer(RECORDS)


def numbers(*argv):
    return [r["mooring_number"] for r in ask(cli, ALL, *argv)["results"]]


def lookups():
    assert numbers("lookup", "Mooring no. 01669", "#764") == ["1669", "764"]
    assert numbers("lookup", "--consent", "071149") == ["1669", "1670"] and numbers("lookup", "--consent", "071149.02") == ["1670"]
    assert numbers("lookup", "1669", "--consent", "071149.01") == ["1669"]
    part = ask(cli, ALL, "lookup", "1669", "99999")
    assert part["meta"]["not_found"] == ["mooring 99999"] and not part["meta"]["partial"] and "Not on the register" in part["meta"]["warnings"][0]
    gone, = ask(cli, ALL, "lookup", "764")["results"]
    assert gone["consent_status"] == "Expired" and gone["expiry_date"] == "2015-05-09"
    for argv in (["99999"], [], ["166%"], ["1' OR '1'='1"], ["--consent", "x"], ["--consent", "071149' OR"], [""], ["1669", "--limit", "5"]):
        ask(cli, ALL, "lookup", *argv, code=2)


def searches():
    assert numbers("search", "--club") == ["1669", "1670"]
    none = ask(cli, ALL, "search", "--status", "none")["results"]
    assert len(none) == 2 and {r["decision"] for r in none} == {"Processing", "Refused"} and all(r["consent_status"] is None for r in none)
    assert numbers("search", "--status", "lapsed") == [] and not ask(cli, ALL, "search", "--status", "lapsed")["meta"]["partial"]
    assert all(r["stern_tie"] for r in ask(cli, ALL, "search", "--stern-tie")["results"]) and len(numbers("search", "--stern-tie")) == 1
    box = ("search", "--bbox", "174.2765,-41.1634,174.277,-41.163")
    assert numbers(*box) == ["1669"]
    shape, = ask(cli, ALL, *box, "--format", "geojson")["features"]
    assert shape["geometry"]["coordinates"] == [174.276519, -41.163323] and shape["properties"]["swing_circle_radius_m"] == 38
    cut = ask(cli, ALL, "search", "--limit", "3")["meta"]
    assert cut["truncated"] and cut["partial"] and cut["matched"] == len(RECORDS)
    assert sum(r["records"] for r in ask(cli, ALL, "summary")["results"]) == len(RECORDS)
    for argv in (["--status", "live"], ["--bbox", "a"], ["--limit", "0"], ["--bbox", "175,-41,174,-40"]):
        ask(cli, ALL, "search", *argv, code=2)


def odd_records():
    high = [r for r in ask(cli, ALL, "search")["results"] if "depth_note" in r]
    assert len(high) == 1 and high[0]["depth_at_mean_high_water_m"] == 0
    missing = copy.deepcopy(RECORDS)
    del missing[0]["attributes"]["VesselLength"]
    missing[0]["geometry"] = ["broken"]
    missing[1]["attributes"].update(ExpiryDate=True, ClubMooring="Maybe", IsSternTieMooring="other")
    data = ask(cli, Layer(missing, page=1), "search")
    assert len(data["results"]) == len(RECORDS)
    assert data["meta"]["incomplete"][0]["unreadable"] == ["VesselLength", "position"]
    assert data["meta"]["incomplete"][1]["unreadable"] == ["expiry_date", "club_mooring", "stern_tie"]
    for day in ("2026-04-05", "2026-09-27"):
        stamp = cli.datetime.fromisoformat(day).replace(tzinfo=cli.nztime.NZ).timestamp() * 1000
        missing[1]["attributes"]["ExpiryDate"] = stamp
        assert cli.record(missing[1])[0]["expiry_date"] == day
    odd = copy.deepcopy(RECORDS)
    one = next(f for f in odd if f["attributes"]["MooringNo"] == "1669")
    one["attributes"].update(SwingCircleRadius="38m", WaterDepthAtMHW=None, ExpiryDate="soon")
    one["geometry"] = {"x": 0, "y": 0}
    data = ask(cli, Layer(odd), "search")
    row = next(r for r in data["results"] if r["mooring_number"] == "1669")
    assert len(data["results"]) == len(RECORDS) and data["meta"]["partial"]
    assert data["meta"]["incomplete"] == [{"mooring_number": "1669", "unreadable": ["position", "expiry_date", "swing_circle_radius_m"]}]
    assert row["swing_circle_radius_m"] is row["expiry_date"] is row["lon"] is row["depth_at_mean_high_water_m"] is None
    code, out, _ = run(cli, Layer(odd), "lookup", "1669")
    assert code == 0 and "Swing circle radius not given" in out and "PARTIAL" in out
    ask(cli, lambda url: {**ALL(url), "success": False}, "search", code=6)
    ask(cli, lambda url: {**ALL(url), "exceededTransferLimit": True}, "search", code=6)
    paged = Layer(RECORDS, page=4)
    assert len(ask(cli, paged, "search")["results"]) == len(RECORDS) and len(paged.asked) == 4
    ask(cli, lambda url: {**ALL(url), "features": []}, "search", code=6)
    ask(cli, Layer([]), "summary", code=6)
    ask(cli, lambda url: {"error": {"code": 400, "message": "Invalid query"}}, "lookup", "1669", code=6)
    failures(cli, "lookup", "1669", empty=4)  # the shared fetcher reads an empty JSON reply as a block
    failures(cli, "summary", empty=4)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    lookups()
    searches()
    odd_records()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
