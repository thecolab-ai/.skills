#!/usr/bin/env python3
"""Offline contract, names, dates, odd rows, empty answers and failures."""
from datetime import date
import json
from pathlib import Path
import sys

import cli
import source
from smoke_test import check_fixtures, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_input():
    for bad in (("latest", "Christchurch"), ("latest", ""), ("latest", "???"), ("latest", "Rangiora", "--place", "Peraki"), ("history",),
                ("history", "Ohoka", "--from", "2026-13-01"), ("history", "Ohoka", "--from", "2030-01-01"), ("nitrates",),
                ("history", "Ohoka", "--from", "2026-05-01", "--to", "2026-04-01")):
        invoke(*bad, code=2)
    oxford = invoke("latest", "Oxford")
    assert len({r["scheme"] for r in oxford["results"]}) == 2 and "matches 2 supplies" in oxford["meta"]["warnings"][0]
    assert {r["scheme"] for r in invoke("latest", "oxford rural 1")["results"]} == {"Oxford Rural 1"}
    assert {r["scheme"] for r in invoke("latest", "Oxford Rural No 2")["results"]} == {"Oxford Urban / Rural 2"}
    year = invoke("history", "Ohoka")
    assert year["results"][0]["sample_date"] >= "2025-11-17" and "Use --from" in year["meta"]["warnings"][0]
    assert len(invoke("history", "Ohoka", "--from", "2022-01-01")["results"]) == 32
    empty = invoke("history", "Ohoka", "--from", "2022-02-01", "--to", "2022-03-01")
    assert empty["results"] == [] and not empty["meta"]["partial"] and empty["meta"]["total"] == 32


def check_odd_rows():
    assert invoke("history", "Ohoka", "--from", "2026-12-01")["results"] == []
    data = invoke("latest", "Rangiora", today=date(2027, 2, 5))
    assert any("OLD" in w and "Smith Street" in w for w in data["meta"]["warnings"])
    data = invoke("latest", change=lambda rows: rows[0]["attributes"].pop("MAV_Value"))
    assert not data["meta"]["partial"]
    data = invoke("latest", change=lambda rows: rows[0]["attributes"].pop("Nitrate"))
    assert data["meta"]["skipped_count"] == 1
    data = invoke("latest", change=lambda rows: rows[0]["attributes"].update(Date="2026-12-31"))
    assert data["meta"]["partial"]
    for field in ({"success": False}, {"exceededTransferLimit": "false"}):
        field["features"] = [{"attributes": dict(OBJECTID=1, Scheme="A", Bore="B", Date="2026-01-01",
                                                Determinand="Nitrate-N", Nitrate=0, Unit="g/m3", MAV_Value=11.3)}]
        invoke("latest", reply=json.dumps(field).encode(), code=6)
    def spoil(rows):
        mine = [r["attributes"] for r in rows if r["attributes"]["Scheme"] == "Rangiora"]
        mine[0]["Nitrate"], mine[1]["Date"], mine[2]["Unit"], mine[3]["Date"] = None, "10/11/2026", " ", "2062-11-10"
    data = invoke("latest", "Rangiora", change=spoil)
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 4 and data["results"]
    assert "Rangiora" in data["meta"]["skipped"][0] and "value" in data["meta"]["skipped"][0]
    assert not invoke("latest", "Ohoka", change=spoil)["meta"]["partial"]  # another supply's bad rows do not matter
    zero = invoke("latest", "Ohoka", change=lambda rows: [r["attributes"].update(Nitrate=0) for r in rows])
    assert zero["results"][0]["value"] == 0
    old = invoke("latest", "Ohoka", today=date(2027, 6, 1))
    assert any(w.startswith("OLD") and "2026-11-17" in w for w in old["meta"]["warnings"])


def check_failures():
    invoke("latest", change=lambda rows: rows.clear(), code=6)
    invoke("latest", change=lambda rows: [r["attributes"].pop("Nitrate") for r in rows], code=6)
    invoke("latest", change=lambda rows: rows.__setitem__(70, rows[0]), code=6)  # a page sent twice
    for reply in (b"", b"[]", b'{"features": [', b'{"fields": []}', b'{"features": [], "exceededTransferLimit": true}',
                  json.dumps({"error": {"code": 400, "message": "Invalid query"}}).encode()):
        invoke("latest", reply=reply, code=6)
    invoke("latest", reply=json.dumps({"error": {"code": 500, "message": "Error performing query"}}).encode(), code=5)
    invoke("latest", reply=json.dumps({"error": {"code": 499, "message": "Token Required"}}).encode(), code=4)
    invoke("latest", fail=source.nzfetch.FetchError("timeout"), code=5)
    invoke("latest", fail=source.nzfetch.UnexpectedReply("HTTP 404"), code=6)
    limited = invoke("latest", fail=source.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    check_fixtures()
    check_input()
    check_odd_rows()
    check_failures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
