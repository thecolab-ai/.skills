#!/usr/bin/env python3
"""Check one event and one live role search."""
from pathlib import Path

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/roles.html").read_text()
ARGS = ["--type", "event"]


def fixture():
    data = cli.parse(BODY, cli.arguments(ARGS), {})
    row, = data["results"]
    assert row["organisation"] == "Example & Company" and row["area"] == "Rosedale"
    assert row["listed_dates"].endswith("0207") and row["start"] is None and row["end"] is None
    assert "inconsistent" in row["warning"]
    assert data["meta"]["total"] == 1 and data["meta"]["paging_complete"]


def main():
    fixture()
    print("[PASS] fixture: mixed-up event dates left unknown")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert 0 < len(result["results"]) <= 10
    print("[PASS] live: Auckland role pages", result["meta"]["pages"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
