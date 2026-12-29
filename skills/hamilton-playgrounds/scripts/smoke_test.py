#!/usr/bin/env python3
"""Check page boundaries and a live playground search."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "results.html").read_text()


def fixtures():
    assert cli.filters(PAGE, "1") == {"1": "Test play", "2": "Example"}
    rows, total, last = cli.matches(PAGE, 10, "1")
    assert total == last == 12
    assert [(r["name"], r["suburb"]) for r in rows] == [("A & B", "North"), ("Other", "South")]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture suburbs and last page")
    data = cli.run(["--facility", "188"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] upstream unavailable")
            raise SystemExit(0)
        raise SystemExit("[FAIL] directory or filter changed")
    assert data["meta"]["facility"] == "Flying fox" and data["results"]
    assert all(r["suburb"] and r["url"].startswith(cli.URL + "/detail/") for r in data["results"])
    print("[PASS] live flying fox filter and playground links")
