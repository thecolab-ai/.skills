#!/usr/bin/env python3
"""Check coordinate handling against trimmed records and probe one live map."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/map.json").read_text())


def fixtures():
    rows = cli.listings(SAMPLE["response"]["resultPacket"])
    assert len(rows) == 5
    tea, = [r for r in rows if r["name"] == "Tea Tree Plaza Interchange"]
    assert tea["longitude"] == 138.69445693710443 and tea["latitude"] == -34.831310224048245
    assert "ParkNRide" in tea["categories"] and "BikeCages" in tea["categories"]
    print("[PASS] fixture map and non-site entries")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["park-ride"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    m = result["meta"]
    assert m["paging_complete"] and m["service_total"] == len(result["results"]) > 0
    print("[PASS] live ParkNRide", m["returned"], "of", m["total_listings"])
