#!/usr/bin/env python3
"""Check distinct National Heritage places and the public layer."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
INDEX = dict(objectIdFieldName="OBJECTID", objectIds=[r["attributes"]["OBJECTID"] for r in SAMPLE["features"]])


def check_fixture():
    rows = {r["place_id"]: r for r in cli.parse(INDEX, SAMPLE)}
    assert len(rows) == 4 and len(rows[105698]["features"]) == 2
    assert rows[105698]["states"] == ["TAS"]
    assert rows[105891]["states"] == ["ACT", "NSW", "VIC"]
    assert rows[105738]["register_date"] == "2005-07-12"
    assert rows[105696]["register_date"] is None and rows[105696]["place_status"] == "Nominated place"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture places")
    result = cli.lookup(["--id", "105698"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", result["error"]["message"])
    else:
        assert len(result["results"]) == 1, result.get("error")
        assert result["results"][0]["name"] == "Macquarie Island"
        print("[PASS] live heritage layer", result["meta"]["total_places"])
