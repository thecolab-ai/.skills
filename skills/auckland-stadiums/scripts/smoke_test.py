#!/usr/bin/env python3
"""Check a trimmed section and the full live event list."""
from pathlib import Path
import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/events.html"
    page = path.read_text(encoding="utf-8")
    rows = cli.parse(page)
    assert len(rows) == 2 and rows[0]["title"] == "Hīkoi & tour"
    assert rows[0]["start"] == "2020-01-08" and rows[1]["venue"] == "Test Park"
    return page


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert len(data["results"]) == data["meta"]["listed"] > 0
        print("[PASS] live event cards", data["meta"]["listed"])
