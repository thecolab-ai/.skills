#!/usr/bin/env python3
"""Check split identifiers in a fixture and the live consolidated table."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/register.html").read_text()


def check_fixture():
    (a, b), skipped = cli.parse(SAMPLE)
    assert not skipped
    assert a["identifiers"] == ["20654592926", "654592926"] and a["trading_name"] == "Auscorporate"
    assert b["identifiers"] == ["667068760", "70667068760"] and b["trading_name"] is None


def main():
    check_fixture()
    print("[PASS] fixture: both identifier orders")
    data = cli.run(["--name", "Advisory"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["meta"]["total"] >= len(data["results"])
    print("[PASS] live", len(data["results"]), "of", data["meta"]["total"], "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
