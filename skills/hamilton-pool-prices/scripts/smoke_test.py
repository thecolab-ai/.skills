#!/usr/bin/env python3
"""Check duplicate pricing and live concessions."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "centre.html").read_text()


def fixtures():
    groups = cli.parse(PAGE, "gallagher")
    assert len(groups) == 4 and len(groups[0]["prices"]) == 4
    first, second, free, bare = groups[0]["prices"]
    assert first["ambiguous"] and second["ambiguous"] and not free["ambiguous"]
    assert first["price_display"] == "$1.20" and second["price_display"] == "$3"
    assert free["price_display"] == "Free" and bare["unit_note"]
    assert groups[1]["prices"][0]["price_display"] == "$3.30"
    assert len(groups[2]["notes"]) == 1


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture duplicate prices and terms")
    data = cli.run(["waterworld", "--search", "hydrotherapy pool concession"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] upstream unavailable")
            raise SystemExit(0)
        raise SystemExit("[FAIL] price panel changed")
    group, = data["results"]
    assert group["notes"] and group["prices"]
    print("[PASS] live hydrotherapy concessions and notes")
