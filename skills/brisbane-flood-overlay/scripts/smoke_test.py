#!/usr/bin/env python3
"""Verify a Brisbane creek polygon and a live planning map query."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/creek.geojson").read_text())


def fixtures():
    features = cli.validate(SAMPLE, [14598], "creek", True)
    assert features[0]["properties"]["OVL2_CAT"] == "FHA_CK5"
    assert features[0]["properties"]["OVL2_DESC"] == "Creek/waterway flood planning area 5"


def main():
    fixtures()
    print("[PASS] fixture creek code and polygon")
    data = cli.lookup(["river", "--point", "153.005", "-27.477", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["paging_complete"] and data["meta"]["total"] > 0
    assert all(r["OVL2_CAT"].startswith("FHA_R") for r in data["results"])
    print("[PASS] live map", data["meta"]["latest_data"], [r["OVL2_DESC"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
