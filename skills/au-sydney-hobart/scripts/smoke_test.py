#!/usr/bin/env python3
"""Check final standings and a known CYCA category winner."""
import json
from pathlib import Path
from unittest.mock import patch
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    start, divisions = cli.check_race(2025, "irc", SAMPLE["race"], SAMPLE["summary"])
    with patch.dict(cli.TABLES, {(2025, "irc"): (1052, 3, 2)}):
        winner, second, retired = cli.parse(2025, "irc", start, divisions, SAMPLE["entries"])
    assert winner["duration"] == "04:01:56:09" and winner["division"] == "6"
    assert second["penalty"] and "1 hour and 5 minutes" in second["note"]
    assert retired["place"] is retired["duration"] is retired["division_place"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["2025", "line", "--yacht", "Master Lock Comanche"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", data["error"]["message"])
    else:
        row, = data["results"]
        assert row["place"] == 1 and row["duration"] == "02:05:03:36"
        assert data["meta"]["time_type"] == "elapsed"
        print("[PASS] live final standings")
