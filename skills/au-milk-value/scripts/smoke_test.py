#!/usr/bin/env python3
"""Check the chart binding, source order and latest week."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    with patch.object(cli, "fetch_text", side_effect=[SAMPLE["chart"], SAMPLE["feed"]]):
        data = cli.lookup(["--weeks", "2"])
    june, july = data["results"]
    assert june["oceania"] == 6.12 and june["australian_wholesale"] == 7.23
    assert july["oceania_season_average"] == 6.11 and july["australian_season_average"] == 7.56
    assert data["meta"]["latest_data"] == july["week"] and data["meta"]["units"] == "AUD/kg milk solids"


if __name__ == "__main__":
    check_fixture()
    live = cli.lookup([])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert len(live["results"]) == 1 and live["meta"]["latest_data"] == live["results"][0]["week"], live
        print("[PASS] fixture and weekly CMV to", live["meta"]["latest_data"])
