#!/usr/bin/env python3
"""Check local times and flags, then read one public list."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8")


def fixture():
    rows, skipped = cli.parse(json.loads(SAMPLE), cli.CINEMAS["vic"][0])
    assert not skipped and [r["time"] for r in rows] == ["12:45", "17:00", "00:00"]
    assert rows[-1]["sold_out"] and rows[-1]["date"] == "2026-12-28"
    assert rows[0]["classification"] is None and rows[0]["notes"][0]["description"] == "Movie Lounge"
    assert rows[1]["minutes"] == 117 and rows[1]["film_url"] == "https://www.thevic.co.nz/movie/another-film"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture times and notes")
    data = cli.lookup(["bridgeway"])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        meta = data["meta"]
        assert len(data["results"]) == meta["total"] > 0 and meta["latest_data"] >= cli.today()
        print("[PASS] Bridgeway sessions", meta["total"], "skipped", meta["skipped_count"])
