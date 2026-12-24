#!/usr/bin/env python3
"""Check a trimmed standings section, then one live competition page."""
from pathlib import Path
import cli


def fixture():
    source = Path(__file__).resolve().parents[1] / "tests/fixtures/table.html"
    page = source.read_text(encoding="utf-8")
    answer = cli.parse(page, cli.URL + "/2026")
    assert answer["meta"]["latest_data"] == "2026-10-18"
    assert answer["meta"]["partial"]  # Two rows of the whole table cannot balance.
    assert [(t["team"], t["table_points"]) for t in answer["results"]] == [
        ("Canterbury", 40), ("Northland", 38)]
    return page


def main():
    fixture()
    print("[PASS] fixture: table, season update and partial coverage")
    result = cli.run(["standings", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = result["meta"]
    assert meta["returned"] == len(result["results"]) > 0
    assert meta["latest_data"].startswith(meta["season"])
    assert result["results"][0]["team"]
    print("[PASS] live standings", meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
