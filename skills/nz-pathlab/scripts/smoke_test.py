#!/usr/bin/env python3
"""Exercise Pathlab's one-page locator and the map's public collection data."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/locations.html").read_text()
ROWS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def sample(*args, page=PAGE, rows=ROWS, count=3):
    overview = dict(i=["location:"] * count, m=[])
    with patch.object(cli, "fetch_text", return_value=page), \
            patch.object(cli, "fetch_json", side_effect=[overview, rows]):
        return cli.lookup(args)


def fixtures():
    data = sample()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["partial"] and meta["total"] == 3
    assert meta["relative_notices"] == ["Pathlab Otūmoetai"] and meta["updated_date"] is None
    assert "15 minutes" in meta["collection_notes"][0] and "holidays" in meta["collection_notes"][1]
    first, second, third = data["results"]
    assert "Saturday" in first["published_hours"] and "December" in first["notice"]
    assert second["city"] is None and "Greerton" in second["address"]
    assert "for lunch" in third["published_hours"] and "23rd December 2026" in third["notice"]
    assert sample("--find", "Otumoetai")["results"] == [third]
    assert sample("--find", "3112")["results"] == [second, third]
    assert not sample("--find", "Greerton")["meta"]["partial"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture closure, lunch break, Saturday hours and absent city")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        print("[PASS] live locations", meta["returned"], "skipped", meta["skipped"],
              "relative wording", meta["relative_notices"])
