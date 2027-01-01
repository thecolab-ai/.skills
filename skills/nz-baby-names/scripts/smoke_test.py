#!/usr/bin/env python3
"""Check a trimmed DIA file and the latest annual list."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
GRAPH = json.loads((FIXTURES / "source-sample.json").read_text(encoding="utf-8"))
SAMPLE = (FIXTURES / "sample.csv").read_bytes()
# Test coverage checks without bundling the full historical series.
HISTORY = "".join(f"{year},{sex},Example,20\n" for year in range(1900, 2023) for sex in "FM").encode()
RAW = SAMPLE + HISTORY


def page(size=len(RAW)):
    graph = json.loads(json.dumps(GRAPH))
    for node in graph["@graph"]:
        if node["@type"] == "schema:DataDownload":
            node["schema:contentSize"] = size
    return '<html><script type="application/ld+json">' + json.dumps(graph) + '</script></html>'


def fixtures():
    _, size, end = cli.release(page(), cli.date(2026, 12, 23))
    assert end.year == 2025 and size == len(RAW)
    rows, skipped = cli.records(RAW, end.year)
    assert len(skipped) == 1 and skipped[0]["year"] == 2025
    assert {r["name"]: r["registrations"] for r in rows if r["year"] == 2023 and
            r["name"].lower() == "mackenzie"} == {"MacKenzie": 10, "Mackenzie": 79}
    assert dict(year=2025, sex="M", name="Te Ariki", registrations=34) in rows
    assert dict(year=2024, sex="F", name="Noah", registrations=11) in rows


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture distinct spellings, multiple words and damaged name")
    result = cli.lookup(["--json"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    meta = result["meta"]
    assert {r["sex"] for r in result["results"]} == {"M", "F"}
    assert all(r["year"] == meta["registration_year"] for r in result["results"])
    print("[PASS] live", meta["latest_data"], meta["returned"], "file rows skipped", meta["skipped_count"])
