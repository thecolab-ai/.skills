#!/usr/bin/env python3
"""Offline index checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import cli

SAMPLE = (Path(__file__).parents[1] / "tests/fixtures/index.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 23)


def check_fixture():
    rows, stamp, total = cli.parse_index(SAMPLE, TODAY)
    assert total == 3 and len(rows) == 2 and stamp == "2026-12-23"
    assert rows[0]["regions"] == ["Brisbane"] and rows[0]["applies"] == "21–30 Dec 2026"
    assert rows[1]["url"].endswith("/27326") and rows[1]["listed_date"] == "2026-12-08"
    assert rows[1]["parks"] == ["Daintree National Park (CYPAL)"]
    assert rows[1]["category"] == "Park or facility closure"


def main():
    check_fixture()
    print("[PASS] fixture region, category, dates and headline discrepancy")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--limit", "1", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    meta = data["meta"]
    assert meta["total_matches"] == meta["parsed_total"] >= 1
    assert meta["partial"] == (meta["advertised_total"] != meta["parsed_total"])
    assert data["results"][0]["listed_date"] == meta["latest_data"]
    assert data["results"][0]["parks"] and data["results"][0]["regions"]
    print("[PASS] live Queensland park alert dates, counts and areas")


if __name__ == "__main__":
    main()
