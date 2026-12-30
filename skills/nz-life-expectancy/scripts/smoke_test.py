#!/usr/bin/env python3
"""Check archived percentiles and one live national comparison."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/source-sample.csv").read_bytes()


def fixtures():
    selected = cli.selection(["--age", "65", "--population", "Māori"])
    rows, skipped, damaged, complete = cli.estimates(SAMPLE.decode(), selected)
    assert not skipped and not damaged and complete
    female, male = rows
    assert female == dict(age_label="65", sex="Female", population="Maori",
                          estimate_years=18.08, lower_95_years=17.92, upper_95_years=18.24)
    assert male["sex"] == "Male" and male["estimate_years"] == 15.6


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture Māori age 65 and interval")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    assert not data["meta"]["partial"]
    assert {r["sex"] for r in data["results"]} == set(cli.SEXES)
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "birth estimates")
