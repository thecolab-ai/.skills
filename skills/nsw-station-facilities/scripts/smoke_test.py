#!/usr/bin/env python3
"""Check location labels and missing amenities in a NSW facilities extract."""
import argparse
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/facilities.csv").read_bytes()


def fixtures():
    args = argparse.Namespace(query=None, bbox=(135, -36, 152, -32), format="json")
    wharf, coach, station = cli.select(SAMPLE, args, {})["results"]
    assert wharf["tsn"] == "2046158" and wharf["modes"] == ["Bus", "Ferry"]
    assert "Toilets" in wharf["facilities"] and coach["facilities"] is None
    assert station["accessibility"][0] == "This location is Not Accessible"
    assert "Wheelchair ramp boarding assistance" in station["accessibility"] and station["short_platform"]
    print("[PASS] fixture location types, absent facilities and accessibility caveats")


if __name__ == "__main__":
    fixtures()
    data = cli.lookup(["Central Station"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data.get("error")
    assert any(r["name"] == "Central Station" and r["tsn"] == "200060" for r in data["results"])
    print("[PASS] live Central Station in", data["meta"]["total"], "locations dated", data["meta"]["latest_data"])
