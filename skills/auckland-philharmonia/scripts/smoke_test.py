#!/usr/bin/env python3
"""Check a trimmed section and the full live concert list."""
from pathlib import Path
import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/concert.html"
    page = path.read_text(encoding="utf-8")
    rows = cli.parse(page, 1)
    assert len(rows) == 1 and rows[0]["title"] == "Hīkoi & song"
    assert rows[0]["start"] == "2027-03-02T18:30+13:00" and rows[0]["venue"] == "Example Hall"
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
        print("[PASS] live concert cards", data["meta"]["listed"])
