#!/usr/bin/env python3
"""Check the trimmed log offline and one live disclosure query."""
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "log.html"


def check_fixture():
    rows = cli.parse_log(SAMPLE.read_text(encoding="utf-8"))
    assert len(rows) == 3 and rows[0]["foi_number"] == "4587"
    assert rows[0]["released"] == "2026-12-18"
    assert rows[1]["title"].startswith("Australia's Net Zero")
    assert rows[2]["foi_number"] is None and rows[2]["url"].endswith("/foi/imf-working-paper")


def main():
    check_fixture()
    print("[PASS] fixture: recent, escaped title and legacy unnumbered entries")
    data = cli.run(["search", "--limit", "1"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["meta"]["total"] and data["results"][0]["released"]
    print("[PASS] live: releases", data["meta"]["total"], "latest", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
