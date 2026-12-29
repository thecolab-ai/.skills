#!/usr/bin/env python3
"""Check an anonymised ballot and a declared 2024 district."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/counts.json").read_text())


def check_fixture():
    declarations, primary, final = SAMPLE
    row = cli.parse(declarations["declaredCandidates"][0], primary, final)
    assert row["declared_on"] == "2024-11-06" and row["formal"] == 33751
    assert row["candidates"][3]["final_votes"] == 19398


def main():
    check_fixture()
    print("[PASS] fixture: primary and final counts")
    data = cli.run(["Ipswich West"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    row = data["results"][0]
    assert row["winner_position"] == 2 and row["declared_on"] == "2024-11-07"
    print("[PASS] live", row["district"], row["formal"], "formal votes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
