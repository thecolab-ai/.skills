#!/usr/bin/env python3
"""Offline sandbag listing types, time, count and error checks."""
import json
from copy import deepcopy

from smoke_test import SAMPLE, ROOT, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    args = ["douglas", "--place", "oval", "--json"]
    missing = deepcopy(SAMPLE)
    del missing["features"][1]["properties"]["note"]
    assert invoke(*args, sample=missing)[0] == 0
    old = dict(SAMPLE, published="2026-12-23T11:59:00Z")
    assert "Stale" in invoke(*args, sample=old)[1]["meta"]["warning"]
    for bad in (None, {}, {"error": {}}, dict(SAMPLE, next="2"), dict(SAMPLE, features=[]),
                dict(SAMPLE, features=SAMPLE["features"][:1] * 2), dict(SAMPLE, published="2025-12-23T11:00:00Z"),
                dict(SAMPLE, published="2027-01-01T11:30:00Z"), dict(SAMPLE, published="2026-12-23T11:00:00")):
        assert invoke(*args, sample=bad)[0] == 6
    for key, value in (("buildingtype", "Sandbag Depot"), ("organisation", "Wrong Council"),
                       ("status", None), ("buildingaddress", " "), ("note", "<script>")):
        bad = deepcopy(SAMPLE)
        bad["features"][1]["properties"][key] = value
        assert invoke(*args, sample=bad)[0] == 6
    for value in (None, "/Date(1898027200123)/", "yesterday"):
        bad = deepcopy(SAMPLE)
        bad["features"][1]["temporal"]["lastupdated"] = value
        assert invoke(*args, sample=bad)[0] == 6
    bad = deepcopy(SAMPLE)
    bad["features"][0]["geometry"]["coordinates"].reverse()
    assert invoke(*args, sample=bad)[0] == 6
    assert invoke("unknown", "--json")[0] == 2
    for option, value in (("--place", " "), ("--place", "Missing"), ("--bbox", "10,10,9,9")):
        assert invoke("douglas", option, value, "--json")[0] == 2
    assert invoke(*args, failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert invoke(*args, failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = invoke(*args, failure=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert code == 4 and data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    report["checks"].append("sandbag_points")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
