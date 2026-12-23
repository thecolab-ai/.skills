#!/usr/bin/env python3
"""Check a trimmed pair of scheduled notices before a live lookup."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)


def check_fixture():
    rows, stamp = cli.parse(SAMPLE, TODAY)
    assert stamp == "2026-12-23T03:06:23.951093" and len(rows) == 2
    assert "Tumut Ponds" in rows[0]["LocationDetail"] and rows[0]["AlertStatus"] == "Upcoming"
    assert "Gulf Bend" in rows[1]["LocationDetail"] and "estimated" in rows[1]["AlertTimeText"]


def main():
    check_fixture()
    print("[PASS] fixture scheduled closures, order and estimated end")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--limit", "1", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    meta = data["meta"]
    assert meta["total_matches"] == meta["feed_count"] >= 1
    assert data["results"][0]["LastModifiedDate"] == meta["latest_data"]
    assert data["results"][0]["LocationDetail"] and data["results"][0]["AlertTimeText"]
    print("[PASS] live NPWS alert times, locations and counts")


if __name__ == "__main__":
    main()
