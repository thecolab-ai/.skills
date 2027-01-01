#!/usr/bin/env python3
"""Check product states and make a single public request."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/boxes.html").read_text()


def fixture():
    rows, skipped, banner = cli.parse(SAMPLE)
    sale, reed = rows
    assert not skipped and "5 Jan" in banner
    assert sale["one_off_nzd"] == sale["subscription_nzd"] == "25.60"
    assert sale["crossed_out_nzd"] == "32.00" and not sale["season_badge"]
    assert reed["one_off_nzd"] == "26.00" and reed["subscription_nzd"] == "20.80"
    assert reed["season_badge"] == "Coming in Jan 2027" and reed["listing_state"] == "OUT OF SEASON"


def main():
    fixture()
    print("[PASS] fixture: one-off, subscription, sale and season labels")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return error["code"]
    meta = data["meta"]
    assert not meta["partial"], meta["skipped"]
    assert len(data["results"]) == meta["total_boxes"]
    print("[PASS] live", meta["total_boxes"], "boxes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
