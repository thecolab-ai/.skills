#!/usr/bin/env python3
"""Offline public sightings error checks."""
import json
from copy import deepcopy

from smoke_test import SAMPLE, ROOT, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for key, value in (("--lga", " "), ("--lga", "missing"), ("--status", "open"),
                       ("--id", "example"), ("--bbox", "155,-20,144,-11")):
        assert invoke(key, value)[0] == 2
    for count in (0, 1, 2001, None):
        assert invoke(count=count)[0] == 6
    for bad in (None, {}, {"error": {}}, dict(SAMPLE, fields=[]), dict(SAMPLE, features=[]),
                dict(SAMPLE, exceededTransferLimit=True), dict(SAMPLE, next="2"),
                dict(SAMPLE, features=SAMPLE["features"][:1] * 2), dict(SAMPLE, spatialReference={"wkid": 3857})):
        assert invoke(sample=bad)[0] == 6
    for key, value in (("lga", None), ("publicstatus", ""), ("sighttime", 1897930000000), ("sighttime", None)):
        bad = deepcopy(SAMPLE)
        bad["features"][0]["attributes"][key] = value
        assert invoke("--id", "example2", sample=bad)[0] == 6
    sample = deepcopy(SAMPLE)
    sample["features"][1]["attributes"]["what_was_observed"] = "Example free text"
    assert invoke(sample=sample)[1]["results"][0]["observation"] is None
    sample["features"][1]["geometry"]["x"] = -16
    assert invoke(sample=sample)[0] == 6
    assert invoke(sample=cli.nzfetch.Blocked("403"))[0] == 4
    assert invoke(sample=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = invoke(sample=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert code == 4 and data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    report["checks"].append("crocodile_cases")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
