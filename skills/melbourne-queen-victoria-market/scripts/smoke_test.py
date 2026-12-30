#!/usr/bin/env python3
"""Check a synthetic trader card and one live sitemap search."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    row = cli.profile(SAMPLE["profile"], dict(url=cli.PROFILES + SAMPLE["id"] + "/", page_modified=SAMPLE["date"]))
    assert row["name"] == "Sample Café" and row["category"] == "Food & Drink"
    assert row["location_lines"] == ["Thursday: A Shed 3", "Sunday: B Shed 7"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture location lines")
    data = cli.read(["search", "coffee"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        meta = data["meta"]
        assert meta["indexed"] >= len(data["results"]) == meta["matched"] > 0
        assert all("coffee" in cli.key(r["trader_id"]) for r in data["results"])
        print("[PASS] live sitemap", meta["matched"], "coffee matches in", meta["indexed"], "profiles", meta["latest_data"])
