#!/usr/bin/env python3
"""Check historical extracts and one current catalogue entry."""
import argparse
import json
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"


def sample(network):
    name = "metropolitan" if network == "metro" else "regional"
    raw = (DIR / (name + ".csv")).read_bytes()
    catalogue = json.loads((DIR / (name + ".json")).read_text())
    catalogue["result"]["resources"][0]["size"] = len(raw)
    return raw, catalogue


def fixtures():
    for network, count in (("metro", 14696050), ("regional", 5925200)):
        raw, data = sample(network)
        year = data["result"]["resources"][0]["name"][-9:]
        args = argparse.Namespace(network=network, station="Southern Cross", bbox=None, format="json")
        row, = cli.select(raw, args, dict(financial_year=year))["results"]
        assert row["annual_entries"] == count
        assert bool(row["daily_averages"]) == (network == "metro")
        print("[PASS] fixture", network, year)


if __name__ == "__main__":
    fixtures()
    result = cli.run(["metro", "Flinders Street", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["latest_data"] and result["results"][0]["annual_entries"] > 0
    print("[PASS] live metro", result["meta"]["financial_year"], result["meta"]["total"])
