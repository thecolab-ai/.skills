#!/usr/bin/env python3
"""Check both price layouts and verify the live inventory count."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/cars.html").read_text()


def fixtures():
    sale, standard = cli.parse(SAMPLE)
    assert sale["price_nzd"] == 8400 and sale["kilometres"] == 12345
    assert sale["on_road_cost_marker"] == "+ORC*" and sale["location"] == "Example East"
    assert standard["price_nzd"] == 12900 and standard["on_road_cost_marker"] is None
    assert standard["listing_id"] == "2222" and standard["url"].endswith("/car/2222/2018-sample-wagon")


def main():
    fixtures()
    print("[PASS] fixture advertised prices and ORC markers")
    data = cli.read(["--make", "Toyota"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total"] >= len(data["results"]) > 0
    assert all(r["make"].lower() == "toyota" for r in data["results"])
    print("[PASS] live inventory and Toyota filter")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
