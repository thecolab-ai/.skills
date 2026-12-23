#!/usr/bin/env python3
"""Verify the second-page fixture and one national adoption page."""
from pathlib import Path

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/list.html").read_text()
ARGS = ["--species", "dogs", "--page", "2"]


def fixture():
    parsed = cli.parse_page(BODY, cli.arguments(ARGS), {})
    assert parsed["meta"]["complete"] and parsed["meta"]["total"] == 41
    row, = parsed["results"]
    assert row["name"] == "Test & Example" and row["location"] == "Example"
    assert row["sex_and_breed"] == "Mixed Breed" and row["id"] == "123456"


def main():
    fixture()
    print("[PASS] fixture: second page, last profile and total")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["meta"]["returned"] == len(result["results"]) > 0
    assert all(row["url"].startswith(cli.SOURCE + "/animal/") for row in result["results"])
    print("[PASS] live: national SPCA profile links", len(result["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
