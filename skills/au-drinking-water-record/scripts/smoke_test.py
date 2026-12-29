#!/usr/bin/env python3
"""Exercise the state chart contract offline, then one real historical lookup."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def sample():
    return json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def offline(source, query="example"):
    with patch.object(cli, "fetch_json", side_effect=[source["catalogue"], source["chart"]]):
        return cli.run(["VIC", "2024", "fluoride", query, "--json"])


def fixture():
    data = offline(sample())
    assert data["meta"]["matches"] == data["meta"]["chart_rows"] == 2
    west, east = data["results"]
    assert west["average"] == 0.5 and west["minimum"] is None
    assert east["minimum"] == 0 and east["average"] is None
    assert east["percentile_95"] == 0.6 and east["unit"] == "mg/L"
    assert offline(sample(), "east")["results"] == [east]


def main():
    fixture()
    print("[PASS] fixture: missing measurements, units and name filtering")
    data = cli.run(["WA", "2024", "hardness", "Dwellingup", "--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert "error" not in data, data
    assert data["meta"]["latest_data"] == "2024"
    assert any(r["community"] == "Dwellingup" and r["unit"] == "mg/L"
               and r["maximum"] is not None for r in data["results"])
    print("[PASS] live: 2024 WA hardness chart, Dwellingup")


if __name__ == "__main__":
    main()
