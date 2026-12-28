#!/usr/bin/env python3
"""Check measurements and a single frame."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/frame.html").read_text()


def fixture():
    item = cli.frame(PAGE, {"url": cli.ROOT + "example-optical.html"})
    assert item["price_aud"] == "150"
    assert (item["lens_width_mm"], item["bridge_mm"], item["temple_length_mm"]) == (51, 18, 140)


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture millimetres and price")
    data = cli.lookup(["frame", "moya-sunglasses"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    item, = data["results"]
    assert item["kind"] == "sunglasses" and item["temple_length_mm"] > 0
    print("[PASS] live", item["name"], item["lens_width_mm"], item["bridge_mm"], item["temple_length_mm"])
