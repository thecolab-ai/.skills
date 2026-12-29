#!/usr/bin/env python3
"""Check the trimmed log offline and one live disclosure query."""
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "log.html"


def check_fixture():
    rows = cli.parse_log(SAMPLE.read_text(encoding="utf-8"), None)
    assert len(rows) == 3 and rows[0]["reference"] == "LEX14370"
    assert rows[0]["access_dates"] == ["2026-12-16"]
    archived = cli.parse_log(SAMPLE.with_name("2024.html").read_text(encoding="utf-8"), "2024")
    assert archived[0]["access"] == "unknown" and archived[0]["reference"] == "LEX11798"
    assert archived[1]["access_dates"] == ["2024-07-22", "2024-09-06"]
    assert archived[1]["files"][1]["url"].endswith("lex10921-sept.pdf")
    assert archived[2]["files"][0]["url"].endswith(".PDF")


def main():
    check_fixture()
    print("[PASS] fixture: missing URL and two-date release")
    data = cli.run(["--limit", "1"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["meta"]["total"] and data["results"][0]["access_dates"]
    print("[PASS] live: entries", data["meta"]["total"], "latest", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
