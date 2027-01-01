#!/usr/bin/env python3
"""Check reduced rate panels and a live car park."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FINDER, PARK = [(ROOT / "tests/fixtures" / f"{n}.html").read_text(encoding="utf-8") for n in ("finder", "park")]


def fixtures():
    with patch.object(cli, "fetch_text", side_effect=[FINDER, PARK]):
        data = cli.read(["sample"])
    assert data["meta"]["more_information"] == "Charges restart at 9am."
    assert data["meta"]["opening_text"].endswith("except events")
    day, night = data["results"]
    assert day["conditions"] == "Valid to 9am"
    assert day["bands"][0] == {"band": "First hour", "drive_up": "Free", "online": "-"}
    assert day["bands"][1] == {"band": "Max", "drive_up": "$27", "online": None}
    assert night["conditions"] == "After 8pm $11" and night["bands"] == []


def main():
    fixtures()
    print("[PASS] fixture finder, ticket conditions and price columns")
    data = cli.read(["care-park-on-wakefield"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert any(r["bands"] for r in data["results"]) and "Wakefield" in data["meta"]["name"]
    print("[PASS] live Wakefield sections", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
