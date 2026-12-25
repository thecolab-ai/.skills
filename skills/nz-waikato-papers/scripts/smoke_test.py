#!/usr/bin/env python3
"""Check a trimmed paper page and one live year."""
from pathlib import Path

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/paper.html").read_text()
ARGS = ["COMPX201", "--year", "2027"]


def fixture():
    meta = {"source_url": cli.BASE + "compx201/2027/"}
    paper, = cli.parse(BODY, "COMPX201", "2027", meta)["results"]
    assert meta["latest_data"] == "2026-11-11T22:44:32+13:00"
    assert paper["key_information"]["Prerequisite(s)"] == "COMPX102"
    row, = paper["occurrences"]
    assert row["location"] == "Hamilton" and row["delivery"] == "In-person"
    assert row["start"] == "2027-03-01" and row["end"] == "2027-06-27"


def main():
    fixture()
    print("[PASS] fixture: academic year, points and offering identity")
    result = cli.run(ARGS)
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    paper, = result["results"]
    assert paper["code"] == "COMPX201" and paper["year"] == "2027"
    assert len(paper["occurrences"]) == result["meta"]["total_occurrences"] > 0
    print("[PASS] live: COMPX201 and teaching periods", result["meta"]["total_occurrences"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
