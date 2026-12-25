#!/usr/bin/env python3
"""Check election figures in the register."""
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "count.html"


def check_fixture():
    row = cli.parse(SAMPLE.read_text(), "Balmain")
    assert row["formal"] == 49997 and row["exhausted"] == 7299
    assert row["candidates"][2]["elected"] and row["candidates"][2]["final_votes"] == 22118


def main():
    check_fixture()
    print("[PASS] fixture: ballot totals and elected flag")
    data = cli.run(["Albury"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    row = data["results"][0]
    assert row["formal"] == 49788 and row["exhausted"] == 6351
    assert any(c["elected"] and c["final_votes"] == 28811 for c in row["candidates"])
    print("[PASS] live: Albury 2023, 49,788 formal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
