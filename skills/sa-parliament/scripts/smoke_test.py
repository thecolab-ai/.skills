#!/usr/bin/env python3
"""Check tracker facts including repeated bill numbers and missing dates."""
from datetime import date
import json
from pathlib import Path

import cli


def sample(key):
    path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / (key + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def check_fixture():
    today = date(2026, 12, 23)
    rows = cli.parse(sample("tenancies"), today)
    assert rows[0]["published_status"] == "2nd Reading" and rows[0]["introduced"] == "2026-09-02"
    assert rows[-1]["bill_number"] == rows[0]["bill_number"] == 25
    assert rows[-1]["session"] != rows[0]["session"]
    assert rows[1]["bill_number"] is None and rows[1]["url"].endswith("/motion/6563")
    missing = cli.parse(sample("housing"), today)
    assert missing[0]["published_status"] is None and missing[1]["introduced"] is None


def main():
    check_fixture()
    print("[PASS] fixture: bill, motion, unknown dates and status")
    data = cli.run(["search", "tenancies", "--limit", "2"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and data["meta"]["latest_data"]
    print("[PASS] live:", data["meta"]["total"], "hits, newest introduction", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
