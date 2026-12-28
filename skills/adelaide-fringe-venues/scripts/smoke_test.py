#!/usr/bin/env python3
"""Check Adelaide Gaol notes offline and a live venue entry."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = cli.datetime(2026, 12, 23, tzinfo=cli.ZoneInfo(cli.ZONE))


def check_fixture():
    rows, meta = cli.details(SAMPLE["page"], cli.PREFIX + "adelaide-gaol", NOW.date())
    assert meta["venue"] == "Adelaide Gaol" and len(rows) == 6
    assert rows[3]["icon"] == "Cross" and rows[3]["text"].startswith("No box office")
    assert "close to the main entrance" in rows[1]["text"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture venue notes")
    result = cli.lookup(["--venue", "adelaide-gaol"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", result["error"]["message"])
    else:
        assert result["meta"]["venue"] == "Adelaide Gaol", result.get("error")
        assert result["meta"]["returned"] == len(result["results"]) >= 6
        print("[PASS] live Adelaide Gaol")
