#!/usr/bin/env python3
"""Check Health NZ's published centre entries and absence statements."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/centres.html").read_text()


def sample(*args, page=PAGE):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        return cli.lookup(args)


def fixtures():
    data = sample()
    assert data["meta"]["latest_data"] == "2024-02-29" and data["meta"]["paging_complete"]
    assert data["meta"]["returned_centres"] == 3 and not data["meta"]["partial"]
    first, second, west, notice = data["results"]
    assert first["centre"] == "Sample Clinic (staff only)"
    assert first["address"] == "Level 1 Sample Street Sampletown 0111"
    assert sample("--find", "taone")["results"] == [west]
    assert sample("--find", "0111")["results"] == [first]
    other = sample("--find", "Elsewhere")
    assert other["results"] == [notice] and "no_centres_notice" in notice
    assert other["meta"]["returned_centres"] == 0


if __name__ == "__main__":
    fixtures()
    print("[PASS] clinic names, subregions, access notes and explicit absences")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["returned_centres"] and m["updated_days_ago"] >= 0
        print("[PASS] live centres", m["returned_centres"], "updated", m["latest_data"], "skipped", m["skipped"])
