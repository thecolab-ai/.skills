#!/usr/bin/env python3
"""Check a trimmed VEC page and a live district."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/district.html").read_text()


def check_fixture():
    row = cli.parse(SAMPLE, "Richmond", "Candidate A, Example")
    assert row["formal"] == 41878 and row["total_votes"] == 44058
    assert row["after_distribution"][0]["party"] is None
    assert row["after_distribution"][1]["votes"] == 27871


def main():
    check_fixture()
    print("[PASS] fixture: declared count distinct from statistical preferences")
    data = cli.run(["Albert Park"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    row, = data["results"]
    assert row["district"] == "Albert Park" and row["elected"]
    print("[PASS] live: Albert Park formal votes", row["formal"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
