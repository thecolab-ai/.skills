#!/usr/bin/env python3
"""Check reduced ad types then a live list."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
LIST = (ROOT / "tests/fixtures/list.html").read_text(encoding="utf-8")


def fixtures():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(LIST.encode(), "text/html", cli.URL)):
        data = cli.read(["--query", "example town"])
        filtered = cli.read(["--amenity", "Covered", "--amenity", "CCTV"])
    assert data["meta"]["footer_parks"] == 1 and data["meta"]["total"] == 2
    assert "differing" in data["meta"]["notice"] and data["meta"]["partial_amenities"] == 1
    group, owner = data["results"]
    assert group["advertised_available"] == 2 and group["advertised_spaces"] == 5
    assert group["rent_nzd"] == "45.50" and group["extra_amenities"] == 1
    assert owner["owner_ad"] and owner["period"] == "monthly" and owner["advertised_available"] is None
    assert owner["listed_amenities"] == ["Uncovered"] and filtered["results"] == [group]


def main():
    fixtures()
    print("[PASS] fixture advertised counts, private listing and incomplete amenities")
    data = cli.read([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
    print("[PASS] live ads", data["meta"]["total"], "skipped", data["meta"]["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
