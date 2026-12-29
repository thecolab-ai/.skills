#!/usr/bin/env python3
"""Check the trimmed log offline and one live disclosure query."""
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "log.html"


def check_fixture():
    rows, updated, skipped = cli.parse_log(SAMPLE.read_text(encoding="utf-8"))
    assert not skipped and len(rows) == 3 and updated.isoformat() == "2026-12-17"
    assert rows[0]["published"] == "2026-12-15" and rows[0]["url"].endswith("95146-document.pdf")
    assert rows[1]["access"] == "request" and rows[1]["url"].endswith("#contactus")
    assert rows[2]["lex_mentions"] == ["93734", "92054"]


def main():
    check_fixture()
    print("[PASS] fixture: PDF, request and cross-referenced release")
    data = cli.run(["--limit", "1"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    if data["meta"]["total"]:
        assert data["results"][0]["published"]
    else:
        assert not data["results"] and data["meta"]["warnings"]
    print("[PASS] live: releases", data["meta"]["total"], "latest", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
