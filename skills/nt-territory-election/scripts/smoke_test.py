#!/usr/bin/env python3
"""Check the fixture and a two-candidate division."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/division.html").read_text()


def check_fixture():
    row, _ = cli.parse(SAMPLE, "Blain")
    assert row["counts"][1]["votes"][row["elected"]] == 2050 and row["quota"] == 2001


def main():
    check_fixture()
    print("[PASS] fixture: primary and final counts")
    data = cli.run(["Daly"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    row, = data["results"]
    assert row["formal"] == 4442 and len(row["counts"]) == 1
    print("[PASS] live", row["division"], row["formal"], "formal votes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
