#!/usr/bin/env python3
"""Check published animal counts and one suburb."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
ARGS = ["--suburb", "Soldiers Hill"]


def fixture(*args, rows=SAMPLE, count=None, year=2026):
    info = {"dataset_id": "annual-animal-registrations-by-suburb", "metas": {"default": {
        "modified": "2026-12-22T16:06:50+00:00", "records_count": len(rows) if count is None else count}}}
    with patch.object(cli, "get", side_effect=[info, rows]), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.fromisoformat(f"{year}-12-23T12:00:00+00:00")
        return cli.read(args or ARGS)


def check_fixture():
    data = fixture()
    recent, older = data["results"]
    assert recent["cats"] == 202 and recent["dogs"] == 396 and recent["latest_year"]
    assert older["cats"] is None and older["dogs"] == 1 and older["missing_counts"] == ["cats"]
    assert data["meta"]["partial"]
    year = fixture("--suburb", "Wendouree", "--year", "2025")
    assert year["results"][0]["dogs"] == 1126 and not year["meta"]["partial"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture registration years, paired and absent counts")
    data = cli.read(ARGS)
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        meta = data["meta"]
        assert meta["paging_complete"] and meta["returned_years"] == len(data["results"]) > 0
        assert all(r["suburb"].casefold() == "soldiers hill" for r in data["results"])
        print("[PASS] live", meta["register_rows"], "source rows,", meta["returned_years"], "years")
