#!/usr/bin/env python3
"""Check the directory fixture and one public listing."""
from datetime import date
import json
from pathlib import Path

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
DAY = date(2026, 12, 23)


def fixture():
    rows, meta = cli.parse(PAGE, DAY)
    assert meta["total"] == 3 and not meta["partial"] and meta["latest_data"] == "2026-12-04"
    seabirds, foundation, wires = rows
    assert seabirds["phones"] == ["0000 000 001 (rescue)", "00 0000 0002 (admin)"]
    assert seabirds["specialities"] == ["Seabirds and shorebirds", "Marine turtles", "Sea snakes"]
    assert foundation["phones"] == [] and foundation["website"].endswith(".com.au/")
    assert wires["map_url"].startswith("https://www.environment.nsw.gov.au/sites/")
    assert wires["specialities"] == ["All species except marine mammals"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture phone roles, areas and species")
    doc = cli.lookup(["WIRES"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert doc["results"] and all(r["area"] and r["specialities"] for r in doc["results"])
    print("[PASS] live directory", doc["meta"]["latest_data"], doc["meta"]["total"],
          "groups, skipped", doc["meta"]["skipped_count"])
