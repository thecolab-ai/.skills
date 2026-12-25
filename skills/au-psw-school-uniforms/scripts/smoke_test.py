#!/usr/bin/env python3
"""Check displayed school prices including both ends of a range."""
from pathlib import Path
from unittest.mock import patch
import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
INDEX = (FIXTURES / "schools.html").read_text()
PAGE = (FIXTURES / "uniforms.html").read_text()


def fixture():
    with patch.object(cli, "MIN_SCHOOLS", 2):
        school = cli.directory(INDEX)["example-college"]
    rows, total, pages = cli.uniforms(PAGE, school, school["url"] + "?page=2", 2)
    assert total == 26 and pages == 2 and len(rows) == 2
    assert (rows[0]["min_aud"], rows[0]["max_aud"]) == ("92.45", "95.20")
    assert rows[1]["min_aud"] == rows[1]["max_aud"] == "7.65"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture single price and range")
    data = cli.lookup(["uniforms", "vermont-primary-school"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    assert data["results"] and data["meta"]["school"] == "Vermont Primary School"
    print("[PASS] live school listing", len(data["results"]), "of", data["meta"]["total"])
