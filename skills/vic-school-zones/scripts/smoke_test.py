#!/usr/bin/env python3
"""Check a real zone triangle, then a point in Melbourne."""
import json
from pathlib import Path

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PRIMARY = json.loads((FILES / "primary.geojson").read_text())
PAGE = (FILES / "catalogue.html").read_text()


def fixtures():
    props, ring = cli.polygon(PRIMARY["features"][0], "2027", {"P6"})
    assert props["School_Name"] == "Movelle Primary School"
    assert cli.point_in_ring(ring, 144.774, -37.737) == "inside"
    assert cli.point_in_ring(ring, *ring[0]) == "boundary"
    assert not cli.point_in_ring(ring, 144.775, -37.75)
    assert cli.intersects(ring, (144.7739, -37.7371, 144.7741, -37.7369))


def main():
    fixtures()
    print("[PASS] fixture primary zone, boundary and box")
    data = cli.lookup(["2027", "prep", "--point", "144.963", "-37.814", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total"] > 1000 and data["meta"]["complete"]
    assert all(r["Year_Level"] == "P6" for r in data["results"])
    print("[PASS] live 2027 primary", [r["School_Name"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
