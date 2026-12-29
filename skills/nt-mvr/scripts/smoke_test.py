#!/usr/bin/env python3
"""Check an example branch and the live post shop page."""
from pathlib import Path
import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/branch.html").read_text()


def fixture():
    stamp, row = cli.parse(PAGE, "darwin", cli.datetime(2026, 12, 23, tzinfo=cli.ACST))
    assert stamp == "2025-11-25T10:00:00+09:30"
    assert row["listed_closures"] == [{"when": "12 October", "wording": "Closed"}]
    assert row["opening_hours"][1:] == ["14 May", "17 June"]
    assert row["theory_test_hours"] == ["By appointment only."]
    print("[PASS] fixture closure, limited dates and theory tests")


if __name__ == "__main__":
    fixture()
    data = cli.lookup(["casuarina"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(int(not skip))
    row, = data["results"]
    assert row["office"] == "MVR Casuarina (post shop)" and row["address"] and row["opening_hours"]
    print("[PASS] live", row["office"], data["meta"]["latest_data"], row["theory_test_hours"])
