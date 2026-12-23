#!/usr/bin/env python3
"""Check a trimmed Parks Victoria listing and one live page."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/conditions.html").read_text(encoding="utf-8")


def check_fixture():
    first, second = cli.parse(SAMPLE)
    assert first["park"] == second["park"] == "You Yangs Regional Park"
    assert "until further notice" in first["text"] and "Great Circle" not in first["text"]
    assert second["title"] == "Great Circle Drive Closed"
    assert "Branding Yard Trail" in second["text"] and "All other popular" in second["text"]
    assert second["url"].endswith("#You-Yangs-Regional-Park")


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture park, multiple notices and nested lists")
    data = cli.read(["--limit", "1"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"])
        else:
            print("[FAIL]", data["error"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["total"] >= m["parks"] >= 1 and len(data["results"]) == 1
        print("[PASS] live listing", m["parks"], "parks", m["total"], "notices")
