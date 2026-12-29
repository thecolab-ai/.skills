#!/usr/bin/env python3
"""Check the location and price join against fixtures and both live pages."""
from pathlib import Path
import cli


def fixture():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = [(root / name).read_text(encoding="utf-8") for name in ("locations.html", "pricing.html")]
    rows = cli.locations(pages[0])
    cli.add_fees(rows, pages[1])
    assert len(rows) == 8 and rows[2]["general_from"] == "FULL"
    return pages


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"], data["meta"]["source_url"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert len(data["results"]) == data["meta"]["listed"]
        if not data["results"]:
            assert "No Auckland venues listed" in data["meta"]["warnings"][-1]
        print("[PASS] live Auckland venues and fees", data["meta"]["listed"])
